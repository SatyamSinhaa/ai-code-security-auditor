package main

import (
	"log"
	"log/slog"
	"net/http"
	"os"

	"github.com/auditor/orchestrator/internal/api"
	"github.com/auditor/orchestrator/internal/cloner"
	"github.com/auditor/orchestrator/internal/queue"
)

func main() {
	// Configure structured JSON logging
	logger := slog.New(slog.NewJSONHandler(os.Stdout, &slog.HandlerOptions{Level: slog.LevelInfo}))
	slog.SetDefault(logger)

	redisURL := os.Getenv("REDIS_URL")
	if redisURL == "" {
		redisURL = "redis://localhost:6379" // Fallback for local execution
		slog.Info("REDIS_URL not set, defaulting to local redis", "url", redisURL)
	}

	slog.Info("connecting to redis", "url", redisURL)
	redisClient, err := queue.NewRedisClient(redisURL)
	if err != nil {
		log.Fatalf("Failed to initialize Redis client: %v", err)
	}

	// Shared scratch directory for cloned repos
	scratchDir := "../scratch" // Use shared folder in the project root
	if envDir := os.Getenv("SCRATCH_DIR"); envDir != "" {
		scratchDir = envDir
	}

	gitCloner := cloner.NewCloner(scratchDir)
	apiHandler := api.NewHandler(redisClient, gitCloner)

	http.HandleFunc("/analyze", apiHandler.AnalyzeHandler)
	http.HandleFunc("/status", apiHandler.StatusHandler) // e.g. /status?id=123

	port := os.Getenv("PORT")
	if port == "" {
		port = "8080"
	}

	slog.Info("orchestrator starting", "port", port)
	if err := http.ListenAndServe(":"+port, nil); err != nil {
		log.Fatalf("Server failed: %v", err)
	}
}
