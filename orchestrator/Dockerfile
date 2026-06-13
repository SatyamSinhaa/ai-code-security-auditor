FROM golang:1.22-alpine AS builder

WORKDIR /app

# Install git for cloning
RUN apk add --no-cache git

COPY go.mod go.sum* ./
RUN go mod download || true # Ignore failure if no go.sum yet

COPY . .

RUN go build -o orchestrator ./main.go

FROM alpine:latest

# Install git in the runtime container since we use os/exec
RUN apk add --no-cache git

WORKDIR /app

COPY --from=builder /app/orchestrator .

# The scratch dir should be mounted here
RUN mkdir -p /app/scratch

EXPOSE 8080

CMD ["./orchestrator"]
