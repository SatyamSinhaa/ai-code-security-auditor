package models

import "time"

// Task represents a code analysis task pushed to the queue.
type Task struct {
	TaskID    string    `json:"task_id"`
	RepoURL   string    `json:"repo_url"`
	Branch    string    `json:"branch"`
	ClonePath string    `json:"clone_path"`
	CreatedAt time.Time `json:"created_at"`
	Status    string    `json:"status"` // pending, processing, completed, failed
}

// AnalyzeRequest represents the JSON payload from the user.
type AnalyzeRequest struct {
	RepoURL string `json:"repo_url"`
	Branch  string `json:"branch"`
}
