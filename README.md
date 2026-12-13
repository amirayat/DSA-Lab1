# DSA Lab 1 — Face Analysis Pipeline

A distributed image-processing project that accepts images, stores them in Azure Blob Storage, and processes them asynchronously with Azure AI Face. Results and request status are stored in PostgreSQL. The worker can also translate detection labels using Azure Translator.

The repository contains three components:

- **API** — FastAPI HTTP interface for submitting images and retrieving request status and results.
- **gRPC** — gRPC server and CLI client that provide an alternative interface to the same Azure-backed pipeline.
- **Worker** — Azure Functions timer-triggered service that consumes Service Bus messages, processes images, and updates PostgreSQL. This directory is a Git submodule.

## Architecture

```text
FastAPI or gRPC client
        |
        +--> PostgreSQL (requests and image status)
        +--> Azure Blob Storage (image upload)
                    |
                Event Grid
                    |
                Service Bus
                    |
             Azure Functions worker
                    |
          Azure AI Face / Translator
                    |
                PostgreSQL
```

The API and gRPC server create request and image records and upload images. Blob-created events are routed through Event Grid to Service Bus. The worker picks up messages, detects faces and attributes, optionally translates labels, and stores the results.

## Repository layout

```text
.
├── api/          FastAPI application
├── grpc/         gRPC server, CLI client, and Protobuf contract
├── worker/       Azure Functions worker (Git submodule)
├── azure_face.py Standalone Azure Face client
├── config.py     Environment-based configuration for azure_face.py
└── test_servicebus.py
```

## Requirements

- Python 3.12
- Git
- Azure resources configured for PostgreSQL, Blob Storage, Event Grid, Service Bus, Azure AI Face, and (optionally) Translator
- Azure Functions Core Tools v4 to run the worker locally

## Clone the repository

Initialize the worker submodule when cloning:

```bash
git clone --recurse-submodules https://github.com/amirayat/DSA-Lab1.git
cd DSA-Lab1
```

If you already cloned without submodules:

```bash
git submodule update --init --recursive
```

The worker has its own Git repository and remote; its source changes and commits are managed separately from the parent repository.

## Configure credentials

Do not commit credentials. Provide the required values through environment variables or the component-specific local settings files, which are ignored by Git.

### API

Set these variables in the environment before starting the API:

```text
POSTGRES_HOST
POSTGRES_PORT                 # optional; defaults to 5432
POSTGRES_DB
POSTGRES_USER
POSTGRES_PASSWORD
BLOB_CONNECTION_STRING
BLOB_CONTAINER_NAME
```

### gRPC

Create `grpc/.env` with:

```dotenv
POSTGRES_HOST=
POSTGRES_PORT=5432
POSTGRES_DB=
POSTGRES_USER=
POSTGRES_PASSWORD=
BLOB_CONNECTION_STRING=
BLOB_CONTAINER_NAME=
GRPC_PORT=50051
```

### Azure Functions worker

For local development, configure `worker/local.settings.json` with the required Azure Functions and service settings:

- `AzureWebJobsStorage` and `FUNCTIONS_WORKER_RUNTIME`
- PostgreSQL: `POSTGRES_HOST`, `POSTGRES_PORT`, `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`
- Service Bus: `SERVICE_BUS_CONNECTION_STRING`, `SERVICE_BUS_QUEUE_NAME`
- Blob Storage: `BLOB_CONNECTION_STRING`, `BLOB_CONTAINER_NAME`
- Face: `AZURE_FACE_KEY`, `AZURE_FACE_ENDPOINT`
- Translator (optional): `TRANSLATOR_KEY`, `TRANSLATOR_REGION`, and optionally `TRANSLATOR_TARGET_LANG` (defaults to `ro`) and `TRANSLATOR_ENDPOINT`

See [worker/README.md](worker/README.md) for worker-specific setup and deployment details.

### Standalone Face client

`azure_face.py` reads `AZURE_FACE_KEY` and `AZURE_FACE_ENDPOINT` from the environment:

```bash
export AZURE_FACE_KEY="your-key"
export AZURE_FACE_ENDPOINT="https://your-resource.cognitiveservices.azure.com/"
python azure_face.py path/to/image.jpg
```

## Run locally

Create a separate virtual environment for each component and install its requirements.

### FastAPI

```bash
cd api
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000/docs` for the interactive API documentation.

### gRPC server and client

```bash
cd grpc
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

In another terminal, with the gRPC environment activated, use the CLI:

```bash
cd grpc
source .venv/bin/activate
python -m client.grpc_cli submit amir path/to/image.jpg
python -m client.grpc_cli status REQUEST_ID
python -m client.grpc_cli result IMAGE_ID
```

See [grpc/README.md](grpc/README.md) for RPC examples and Protobuf stub generation.

### Azure Functions worker

```bash
cd worker
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
func start
```

The worker checks the queue on its timer schedule. Local Azure settings must be configured before it can connect to cloud services.

## API endpoints

- `GET /` and `GET /health` — service health
- `GET /db-check` — database connectivity check
- `POST /submit` — submit one or more images
- `GET /status/{request_id}` — check request progress
- `GET /result/{image_id}` — retrieve an image result

## Security notes

- Never commit `.env`, `local.settings.json`, connection strings, keys, or passwords.
- Rotate any Azure keys or connection strings that have been exposed, and update the corresponding environment settings.
- Use least-privilege credentials for local development and deployment.

## License

Laboratory work for the Distributed Systems and Algorithms course at Kaunas University of Technology.
