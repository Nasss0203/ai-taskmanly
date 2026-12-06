# Security group `taskmanly-ai-staging-sg`

| Direction | Protocol | Port | Source / destination | Why |
|---|---|---|---|---|
| Inbound | TCP | 8000 | Elastic IP of the NestJS staging EC2, `/32` | NestJS calls `/internal/v1/*` with `X-Internal-Service-Token` |
| Outbound | All | All | `0.0.0.0/0` | ECR, Ollama model registry, Session Manager, CloudWatch Logs |

No other inbound rule: no SSH (use Session Manager), and Ollama's port 11434 is not published by `compose.yml`.

Traffic on port 8000 is plain HTTP between two fixed IPs. The token and page text are not encrypted on the way; this is accepted for staging test data only.
