package cloner

import (
	"context"
	"fmt"
	"log/slog"
	"os"
	"os/exec"
	"path/filepath"
	"time"
)

type Cloner struct {
	baseScratchDir string
}

func NewCloner(baseScratchDir string) *Cloner {
	if err := os.MkdirAll(baseScratchDir, 0755); err != nil {
		slog.Warn("failed to create base scratch dir", "dir", baseScratchDir, "error", err)
	}
	return &Cloner{
		baseScratchDir: baseScratchDir,
	}
}

// CloneAsync clones the repository to a temporary directory and returns the path.
// It runs synchronously here but is meant to be called from a goroutine in the handler.
func (c *Cloner) Clone(ctx context.Context, repoURL, branch, taskID string) (string, error) {
	clonePath := filepath.Join(c.baseScratchDir, taskID)

	// Clean up if it already exists
	os.RemoveAll(clonePath)

	args := []string{"clone", "--depth", "1"}
	if branch != "" {
		args = append(args, "--branch", branch)
	}
	args = append(args, repoURL, clonePath)

	slog.Info("cloning repository", "task_id", taskID, "repo", repoURL, "branch", branch, "path", clonePath)

	// Set a reasonable timeout for git clone
	cmdCtx, cancel := context.WithTimeout(ctx, 120*time.Second)
	defer cancel()

	cmd := exec.CommandContext(cmdCtx, "git", args...)
	
	// If a Github token is provided in the environment, we could potentially inject it here,
	// but for public repos, standard clone is fine.

	output, err := cmd.CombinedOutput()
	if err != nil {
		return "", fmt.Errorf("git clone failed: %v, output: %s", err, string(output))
	}

	return clonePath, nil
}
