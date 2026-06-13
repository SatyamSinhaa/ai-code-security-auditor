package queue

import (
	"context"
	"encoding/json"
	"fmt"
	"log/slog"
	"time"

	"github.com/auditor/orchestrator/internal/models"
	"github.com/redis/go-redis/v9"
)

type RedisClient struct {
	client *redis.Client
}

func NewRedisClient(redisURL string) (*RedisClient, error) {
	opts, err := redis.ParseURL(redisURL)
	if err != nil {
		return nil, fmt.Errorf("invalid redis url: %v", err)
	}

	client := redis.NewClient(opts)

	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()

	if err := client.Ping(ctx).Err(); err != nil {
		return nil, fmt.Errorf("failed to connect to redis: %v", err)
	}

	return &RedisClient{client: client}, nil
}

func (r *RedisClient) PublishTask(ctx context.Context, task models.Task) error {
	taskBytes, err := json.Marshal(task)
	if err != nil {
		return fmt.Errorf("failed to marshal task: %v", err)
	}

	// Push task to the list/queue
	err = r.client.LPush(ctx, "code_analysis_queue", taskBytes).Err()
	if err != nil {
		return fmt.Errorf("failed to lpush task: %v", err)
	}

	// Set initial status in a hash
	err = r.client.HSet(ctx, fmt.Sprintf("task:%s", task.TaskID), "status", "pending", "repo_url", task.RepoURL).Err()
	if err != nil {
		slog.Error("failed to set task status hash", "task_id", task.TaskID, "error", err)
	}

	return nil
}

func (r *RedisClient) GetTaskStatus(ctx context.Context, taskID string) (map[string]string, error) {
	status, err := r.client.HGetAll(ctx, fmt.Sprintf("task:%s", taskID)).Result()
	if err != nil {
		return nil, fmt.Errorf("failed to get task status: %v", err)
	}
	return status, nil
}
