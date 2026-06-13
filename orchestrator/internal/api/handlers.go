package api

import (
	"context"
	"encoding/json"
	"log/slog"
	"net/http"
	"time"

	"github.com/auditor/orchestrator/internal/cloner"
	"github.com/auditor/orchestrator/internal/models"
	"github.com/auditor/orchestrator/internal/queue"
	"github.com/google/uuid"
)

type Handler struct {
	redisClient *queue.RedisClient
	gitCloner   *cloner.Cloner
}

func NewHandler(redisClient *queue.RedisClient, gitCloner *cloner.Cloner) *Handler {
	return &Handler{
		redisClient: redisClient,
		gitCloner:   gitCloner,
	}
}

func (h *Handler) AnalyzeHandler(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	var req models.AnalyzeRequest
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		http.Error(w, "Invalid JSON payload", http.StatusBadRequest)
		return
	}

	if req.RepoURL == "" {
		http.Error(w, "repo_url is required", http.StatusBadRequest)
		return
	}

	taskID := uuid.New().String()
	task := models.Task{
		TaskID:    taskID,
		RepoURL:   req.RepoURL,
		Branch:    req.Branch,
		CreatedAt: time.Now().UTC(),
		Status:    "pending",
	}

	slog.Info("received analysis request", "task_id", taskID, "repo", req.RepoURL)

	// Set initial status in redis to pending
	ctx := r.Context()
	if err := h.redisClient.PublishTask(ctx, task); err != nil {
		slog.Error("failed to publish initial task state", "error", err)
	}

	// Goroutine to handle clone and queue push
	go func(t models.Task) {
		bgCtx := context.Background()
		
		// Update status: cloning
		// (Simplification: updating via HSET directly or adding a method)
		
		clonePath, err := h.gitCloner.Clone(bgCtx, t.RepoURL, t.Branch, t.TaskID)
		if err != nil {
			slog.Error("clone failed", "task_id", t.TaskID, "error", err)
			return // ideally update status to failed
		}

		t.ClonePath = clonePath

		// Now publish to the queue for the python worker
		if err := h.redisClient.PublishTask(bgCtx, t); err != nil {
			slog.Error("failed to publish task", "task_id", t.TaskID, "error", err)
		} else {
			slog.Info("task published to queue", "task_id", t.TaskID)
		}
	}(task)

	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(http.StatusAccepted)
	json.NewEncoder(w).Encode(map[string]string{
		"task_id": taskID,
		"status":  "accepted",
		"message": "Task queued for cloning and analysis",
	})
}

func (h *Handler) StatusHandler(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodGet {
		http.Error(w, "Method not allowed", http.StatusMethodNotAllowed)
		return
	}

	taskID := r.URL.Query().Get("id")
	if taskID == "" {
		http.Error(w, "id query parameter is required", http.StatusBadRequest)
		return
	}

	status, err := h.redisClient.GetTaskStatus(r.Context(), taskID)
	if err != nil {
		slog.Error("failed to get task status", "task_id", taskID, "error", err)
		http.Error(w, "Failed to get status", http.StatusInternalServerError)
		return
	}

	if len(status) == 0 {
		http.Error(w, "Task not found", http.StatusNotFound)
		return
	}

	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(status)
}
