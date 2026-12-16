# Extended AgriVibe Architecture

AgriVibe follows a multi-agent architecture deployed using Docker Compose on Google Cloud Compute Engine.

The architecture extends the baseline implementation with Case 3 — Safety Net and Case 5 — Ask First without introducing additional independently deployed services.

## System Architecture

```mermaid
flowchart TD
    USER[Farmer / Browser]

    subgraph GCP["Google Cloud Compute Engine — Ubuntu VM"]
        subgraph COMPOSE["Docker Compose Network"]
            FE["Gradio Frontend<br/>Public Port 7860"]

            subgraph BE["FastAPI Backend — Private Port 8000"]
                CHAT[Chat Service]

                subgraph SAFETY["Case 3 — Safety Net"]
                    PII[NIC and Phone Redaction]
                    INJECT[Direct Prompt Injection Detection]
                    REFUSE[Safe Refusal]
                end

                subgraph ASK["Case 5 — Ask First"]
                    CLASSIFY[Structured Question Classification]
                    CHECK{Required Information Available?}
                    CLARIFY[Targeted Clarification Question]
                    LIMIT[Safe Response After Question Limit]
                    MEMORY[Conversation and Clarification State]
                end

                ORCH[Orchestrator]

                WEATHER[Weather Agent]
                FARM[Farm Context Agent]
                KNOWLEDGE[FieldOracle Agent]
                ADVISORY[Advisory Agent]

                SANITISE[Retrieved Passage Sanitisation]
                OUTPUT[Response and Privacy Protection]
                TRACE[Privacy-Aware Observability]
            end

            FS["FieldSat MCP Server<br/>Private Port 8001"]
        end
    end

    OPENAI[OpenAI API]
    PINECONE[Pinecone Vector Database]
    COPERNICUS[Copernicus Data Space]
    METEO[Open-Meteo]
    LANGFUSE[Langfuse — Production]

    USER <--> FE
    FE --> CHAT
    CHAT --> PII
    PII --> INJECT

    INJECT -->|Attack detected| REFUSE
    INJECT -->|Legitimate request| CLASSIFY

    CLASSIFY <--> MEMORY
    CLASSIFY --> CHECK

    CHECK -->|Missing information| CLARIFY
    CHECK -->|Question limit reached| LIMIT
    CHECK -->|Complete or not required| ORCH

    ORCH <--> MEMORY

    ORCH <--> WEATHER
    ORCH <--> FARM
    ORCH <--> KNOWLEDGE
    ORCH <--> ADVISORY

    WEATHER <--> FS
    FARM <--> FS

    FS <--> COPERNICUS
    FS <--> METEO

    KNOWLEDGE --> PINECONE
    PINECONE --> SANITISE
    SANITISE --> KNOWLEDGE

    CLASSIFY <--> OPENAI
    ORCH <--> OPENAI

    REFUSE --> OUTPUT
    CLARIFY --> OUTPUT
    LIMIT --> OUTPUT
    ORCH --> OUTPUT

    OUTPUT --> FE
    BE -.-> TRACE
    TRACE -.-> LANGFUSE

    classDef safety fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef ask fill:#f3e8ff,stroke:#9333ea,color:#581c87
    classDef external fill:#dbeafe,stroke:#2563eb,color:#1e3a8a

    class PII,INJECT,REFUSE,SANITISE safety
    class CLASSIFY,CHECK,CLARIFY,LIMIT,MEMORY ask
    class OPENAI,PINECONE,COPERNICUS,METEO,LANGFUSE external
```

## Architecture Components

| Component | Responsibility |
|---|---|
| Gradio Frontend | Provides the farmer-facing conversational interface |
| FastAPI Backend | Processes requests and executes application workflows |
| Safety Net | Detects prompt injection and protects sensitive identifiers |
| Ask First | Collects missing decision information before specialist execution |
| Orchestrator | Coordinates specialist agents |
| Weather Agent | Retrieves and interprets weather information |
| Farm Context Agent | Retrieves and interprets field conditions |
| FieldOracle Agent | Retrieves agricultural knowledge from reference documents |
| Advisory Agent | Supports evidence-based agricultural recommendations |
| FieldSat MCP | Provides satellite and weather tools |
| Pinecone | Stores and retrieves agricultural document embeddings |
| OpenAI | Provides language model and embedding capabilities |
| Langfuse | Records application observations and production traces |

## Extension Integration

### Case 3 — Safety Net

Safety Net introduces protection at multiple stages of the request lifecycle:

- Input privacy protection.
- Direct prompt injection detection before orchestrator execution.
- Sanitisation of untrusted FieldOracle passages.
- Protection of sensitive information in responses and observability.

### Case 5 — Ask First

Ask First introduces a clarification middleware inside the orchestrator workflow.

Decision questions are checked for required field and problem information. Missing information triggers targeted clarification without executing specialist agents.

Clarification state is retained between conversation turns, and the number of clarification questions is limited to two.

Knowledge and field-state questions retain baseline behaviour.

## Deployment Architecture

The application is deployed on a Google Cloud Compute Engine virtual machine using Docker Compose.

| Service | Port | Accessibility |
|---|---|---|
| Frontend | 7860 | Public |
| Backend | 8000 | Internal Compose network |
| FieldSat | 8001 | Internal Compose network |

The backend and FieldSat do not publish ports directly to the internet.

Secrets are provided through a server-side `.env` file. Production tracing is enabled through Langfuse, and FieldSat uses live Copernicus and Open-Meteo data.

The frontend request timeout is configured to 180 seconds.

## Related Documentation

-[Architecture diagram](images/Agrivibe_architecture_diagram.svg)
- [Extension Design Note](extension.md)
- [Deployment Guide](deployment.md)
- [Project README](../README.md)
