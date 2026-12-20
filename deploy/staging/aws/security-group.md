# Security group `taskmanly-ai-staging-sg`

| Direction | Protocol | Port | Source / destination | Why |
|---|---|---|---|---|
| Inbound | TCP | 8000 | NestJS VPC `10.20.0.0/16`, through VPC Peering | NestJS calls `/internal/v1/*` with `X-Internal-Service-Token` |
| Outbound | All | All | `0.0.0.0/0` | ECR, Ollama model registry, Session Manager, CloudWatch Logs |

No other inbound rule: no SSH (use Session Manager), and Ollama's port 11434 is not published by `compose.yml`.

The NestJS instances are replaced by Auto Scaling, so the rule uses their VPC range instead of one IP. Both VPCs need a route to the other through the peering connection, and NestJS calls the private IP of this EC2.

Traffic on port 8000 is plain HTTP inside the peered VPCs, not over the internet. The token and page text are not encrypted on the way; this is accepted for staging test data only.
