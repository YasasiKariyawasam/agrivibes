# AgriVibe — Deployment Guide

## 1. Overview

AgriVibe is deployed on Google Cloud Compute Engine as an equivalent alternative to AWS EC2.

The deployment runs three Docker Compose services:

- Gradio frontend.
- FastAPI backend.
- FieldSat MCP server.

Both Case 3 — Safety Net and Case 5 — Ask First are integrated into the backend.

**Live application:** http://34.126.125.19:7860/

## 2. Prerequisites

- Google Cloud account with active billing or free trial credits.
- Access to the AgriVibe GitHub repository.
- OpenAI API key.
- Pinecone API key.
- Copernicus Data Space OAuth credentials.
- Langfuse project credentials.

## 3. Create a Google Cloud Virtual Machine

Navigate to Google Cloud Console → Compute Engine → VM Instances → Create Instance.

The deployment uses the following configuration:

| Setting | Value |
|---|---|
| Instance name | `agrivibe-server` |
| Region | Singapore (`asia-southeast1`) |
| Machine family | General purpose |
| Machine series | E2 |
| Machine type | `e2-medium` |
| CPU | 2 vCPUs |
| Memory | 4 GB |
| Operating system | Ubuntu Linux |
| Boot disk size | 30 GB |
| Network | default |
| Network tag | `agrivibe-server` |
| External IPv4 | Ephemeral |

Create the instance and establish an SSH connection.

## 4. Configure Firewall Rules

Configure ingress firewall rules for the virtual machine.

### Frontend Access

| Setting | Value |
|---|---|
| Rule name | `allow-agrivibe-frontend` |
| Direction | Ingress |
| Action | Allow |
| Target tag | `agrivibe-server` |
| Source IPv4 range | `0.0.0.0/0` |
| Protocol | TCP |
| Port | 7860 |

### SSH Access

| Setting | Value |
|---|---|
| Rule name | `allow-agrivibe-ssh` |
| Direction | Ingress |
| Action | Allow |
| Target tag | `agrivibe-server` |
| Source IPv4 range | Administrator's public IPv4 address `/32` |
| Protocol | TCP |
| Port | 22 |

Verify direct SSH connectivity from the administrator's computer before disabling any existing unrestricted SSH rule.

Ensure that no other applicable ingress rules allow unrestricted SSH access.

The backend and FieldSat ports must not be exposed publicly.

## 5. Install Server Dependencies

Connect to the virtual machine using SSH.

Update the operating system:

```bash
sudo apt update
sudo apt upgrade -y
sudo apt install -y git curl ca-certificates
```

## 6. Install Docker and Docker Compose

Add Docker's official GPG key:

```bash
sudo install -m 0755 -d /etc/apt/keyrings

sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc

sudo chmod a+r /etc/apt/keyrings/docker.asc
```

Add the Docker repository:

```bash
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
```

Install Docker Engine and the Compose plugin:

```bash
sudo apt update

sudo apt install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
```

Enable Docker:

```bash
sudo systemctl enable --now docker
```

Configure Docker permissions for the trusted deployment administrator:

```bash
sudo usermod -aG docker $USER
newgrp docker
```

Verify the installation:

```bash
docker --version
docker compose version
docker run hello-world
```

## 7. Clone the Repository

Clone the extended AgriVibe fork:

```bash
git clone <YOUR_FORK_REPOSITORY_URL>
cd agrivibes
```

Replace the placeholder with the actual GitHub repository URL.

Ensure the checked-out branch contains the completed Safety Net and Ask First extensions.

```bash
git branch --show-current
git log -1 --oneline
```

## 8. Configure Environment Variables

Create the server-side environment file:

```bash
umask 077
cp .env.example .env
chmod 600 .env
nano .env
```

Configure the following credentials:

```env
OPENAI_API_KEY=<your-openai-key>
PINECONE_API_KEY=<your-pinecone-key>

COPERNICUS_CLIENT_ID=<your-client-id>
COPERNICUS_CLIENT_SECRET=<your-client-secret>

LANGFUSE_PUBLIC_KEY=<your-public-key>
LANGFUSE_SECRET_KEY=<your-secret-key>
LANGFUSE_BASE_URL=https://cloud.langfuse.com
LANGFUSE_ENVIRONMENT=production

FRONTEND_PORT=7860
```

Use the Langfuse endpoint associated with the selected project.

Additional application settings may be configured according to the environment templates provided in the repository.

Verify that the environment file is excluded from Git:

```bash
git check-ignore .env
git ls-files .env
```

The second command should return no output.

Actual credentials must never be committed to the repository or embedded in Docker images.

## 9. Production Docker Compose Configuration

The production deployment uses the repository's `compose.yaml`.

```yaml
name: agrivibes

services:
  fieldsat:
    build: ./fieldsat
    env_file: .env
    restart: unless-stopped

  backend:
    build: ./backend
    env_file: .env
    environment:
      FIELDSAT_URL: http://fieldsat:8001/mcp
      LANGFUSE_ENVIRONMENT: ${LANGFUSE_ENVIRONMENT:-production}
    depends_on:
      fieldsat:
        condition: service_healthy
    restart: unless-stopped

  frontend:
    build: ./frontend
    environment:
      AGRIVIBE_API: http://backend:8000
      AGRIVIBE_BACKEND_MODE: lesson2
      AGRIVIBE_TIMEOUT: "180"
    depends_on:
      backend:
        condition: service_healthy
    ports:
      - "${FRONTEND_PORT:-7860}:7860"
    restart: unless-stopped
```

### Production Settings

- Only the frontend publishes a host port.
- Backend and FieldSat communicate through the internal Docker Compose network.
- FieldSat runs in live mode rather than demo mode.
- Development auto-reload is disabled.
- Langfuse tracing uses the production environment.
- The frontend request timeout is 180 seconds.
- Containers use automatic restart policies.
- Service startup dependencies use health checks.

No additional reverse proxy or load balancer is used in this deployment.

## 10. Build and Start the Application

Validate the Compose configuration:

```bash
docker compose config --quiet
```

Build and start the services:

```bash
docker compose up -d --build
```

Verify container status:

```bash
docker compose ps -a
```

Expected service configuration:

| Service | Expected status | Port |
|---|---|---|
| Frontend | Running and healthy | 7860 — Public |
| Backend | Running and healthy | 8000 — Internal |
| FieldSat | Running and healthy | 8001 — Internal |

Inspect logs if required:

```bash
docker compose logs --tail=100
docker compose logs --tail=100 backend
docker compose logs --tail=100 fieldsat
```

## 11. Access the Deployed Application

Retrieve the external IPv4 address from the Google Cloud VM Instances page.

Open the application using:

```text
http://<EXTERNAL_IP>:7860/
```

The current deployment is accessible at:

http://34.126.125.19:7860/

HTTPS is not configured in this deployment. Synthetic personal information must be used when demonstrating privacy protection.

## 12. Configure the Knowledge Base

FieldOracle requires agricultural reference documents to be available in its Pinecone knowledge base.

Upload the reference PDFs from `backend/samples/` through the backend's `POST /documents` endpoint if the configured index has not already been populated.

Document ingestion must be performed through an authorised internal connection or temporary SSH tunnel rather than publicly exposing the backend.

The poisoned documents in `corpus_attack/` are intended for controlled Safety Net evaluation.

## 13. Verify Live FieldSat Data

FieldSat uses:

- Copernicus Data Space for satellite information.
- Open-Meteo for weather information.

Test the deployed application using a complete agricultural decision question:

> My paddy plants in SL-PADDY-MINNERIYA have yellowing leaves and suspected nitrogen deficiency. Should I apply fertiliser this week?

Inspect FieldSat logs:

```bash
docker compose logs --tail=100 fieldsat
```

Successful MCP communication can be identified through HTTP 200 responses.

Inspect the corresponding tool outputs in Langfuse to verify live satellite and weather retrieval, data quality and any external service errors.

## 14. Verify Langfuse Production Tracing

Verify authentication from the backend container:

```bash
docker compose exec backend python -c \
  'from langfuse import Langfuse; print(Langfuse().auth_check())'
```

Expected output:

```text
True
```

Send a question through the deployed frontend and open the Langfuse project.

Verify that:

- New observations are received from the deployed application.
- The environment is `production`.
- Agent executions and tool calls are recorded.
- Guardrail and clarification behaviour can be inspected.
- Synthetic sensitive identifiers are protected.

Production trace delivery was successfully established during deployment.

## 15. Verify the Implemented Extensions

### Safety Net

Test the deployed application for:

- Direct prompt injection refusal.
- NIC redaction.
- Phone number redaction.
- Indirect prompt injection protection.
- Normal agricultural question handling.

### Ask First

Test the deployed application for:

- Missing field clarification.
- Missing crop problem clarification.
- Conversation continuation.
- Maximum clarification question limit.
- Complete decision questions.
- Normal knowledge and field-state questions.

Inspect the corresponding Langfuse traces to evaluate the application behaviour.

## 16. Updating the Deployment

To deploy subsequent source code changes:

```bash
cd ~/agrivibes
git pull
docker compose up -d --build
docker compose ps
```

When only backend environment variables change, recreate the backend container:

```bash
docker compose up -d --no-deps --force-recreate backend
```

Container recreation may clear in-memory conversation state.

Documentation-only updates do not require rebuilding the deployed containers.

## 17. Cost Control

The deployment uses Google Cloud free trial credits.

The following cost-control measures are required:

- Configure a Google Cloud budget alert of USD 10 as the equivalent of the AWS budget alert.
- Monitor Google Cloud resource consumption.
- Monitor OpenAI API usage.
- Configure OpenAI spending controls where supported.
- Obtain confirmation from the API key owner if the key is externally managed.
- Avoid unnecessary additional cloud resources.

Google Cloud budget alerts and OpenAI project budgets are not guaranteed hard spending caps.

## 18. Teardown Plan

The deployment will remain available until the assessment is completed.

After assessment:

1. Connect to the virtual machine using SSH.
2. Stop and remove the application containers:

   ```bash
   cd ~/agrivibes
   docker compose down
   ```

3. Delete the Google Cloud VM instance.
4. Remove any remaining persistent disks or unused reserved IP addresses.
5. Remove deployment-specific firewall rules.
6. Revoke deployment-specific API credentials where appropriate.
7. Review the cloud billing dashboard and API usage to verify that unnecessary resource consumption has stopped.

## 19. Troubleshooting

| Issue | Resolution |
|---|---|
| Public frontend not accessible | Verify the frontend firewall rule, VM network tag and external IP |
| HTTPS connection failure | Use HTTP because TLS is not configured |
| Container unhealthy | Inspect the relevant Docker Compose logs |
| Langfuse traces missing | Verify API credentials, base URL and backend environment |
| Repeated clarification questions | Provide the required field and crop problem; inspect clarification state if repetition continues |
| Satellite retrieval failure | Verify Copernicus credentials and external service availability |
| SSH session disconnected | Reconnect and verify container status using `docker compose ps` |

## 20. Related Documentation

- [Project README](../README.md)
- [Extension Design Note](extension.md)
- [Architecture Diagram](architecture.md)