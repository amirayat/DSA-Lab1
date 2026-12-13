# dsa-lab1-grpc

gRPC server and CLI client for the DSA Lab 1 distributed image-analysis pipeline. Implements Part 3 (Option D) of the lab: a gRPC interface for submitting images and retrieving detection results, while all Azure cloud services continue to run unchanged.

**Course:** Distributed Systems and Algorithms (T120M337) — KTU
**Student:** Amir Ayat · **Internal Code:** F3319 · **Variant:** 7 (Azure AI Face)

---

## Overview

This project provides a standalone gRPC server that acts as the client-facing gateway to the DSA Lab 1 system. It replaces the FastAPI layer for the local Part 3 demonstration, while the FastAPI app continues to run on Azure App Service for Parts 1 and 2.

The gRPC server performs only two roles:
1. WRITE PATH — accept images, upload them to Azure Blob Storage, and insert database rows.
2. READ PATH — query PostgreSQL for request status and image results.

Everything else (Event Grid, Service Bus, Azure Function worker, Azure AI Face, Azure Translator, PostgreSQL) remains on Azure and is untouched.

---

## Why a Local gRPC Server

Running the gRPC server locally avoids the complexity of HTTP/2 configuration on Azure App Service, while still demonstrating a fully functional gRPC interface that communicates with the Azure cloud backend end-to-end. The FastAPI app on Azure is kept intact as evidence for Parts 1 and 2.

---

## Architecture

Client (grpc_cli.py)
        |
        | gRPC (Protocol Buffers over HTTP/2, port 50051)
        v
gRPC Server (server.py + app/grpc_server.py)
        |
        +-- PostgreSQL wire protocol (asyncpg, port 5432) --> Azure Database for PostgreSQL
        |
        +-- HTTPS (azure-storage-blob) --------------------> Azure Blob Storage
                                                                  |
                                                                  | BlobCreated event
                                                                  v
                                                             Azure Event Grid
                                                                  |
                                                                  v
                                                             Azure Service Bus
                                                             (image-processing-queue)
                                                                  |
                                                                  v
                                                    Azure Function worker (30s timer, on Azure)
                                                                  |
                                                                  +--> Azure AI Face
                                                                  +--> Azure Translator
                                                                  |
                                                                  v
                                                             PostgreSQL update

---

## Communication Protocols in the System

The system is intentionally polyglot — each hop uses the protocol best suited to its purpose:

- Client <-> gRPC Server  : gRPC (Protobuf over HTTP/2, port 50051)
- gRPC Server <-> PostgreSQL : PostgreSQL wire protocol via asyncpg (TCP, port 5432)
- gRPC Server <-> Blob Storage : HTTPS REST (Azure SDK)
- Blob -> Event Grid -> Service Bus : Azure-managed HTTPS events
- Service Bus <-> Azure Function : AMQP 1.0
- Azure Function <-> Azure Face / Translator : HTTPS REST

The gRPC server acts as a gateway between the client-facing gRPC interface and the cloud-internal PostgreSQL + Blob Storage access. It does NOT use gRPC to talk to PostgreSQL — the native PostgreSQL wire protocol is used, since it is optimized for SQL, transactions, and connection pooling.

---

## Protobuf Contract (face_service.proto)

The gRPC interface is defined by protos/face_service.proto using Protocol Buffers (Proto3). It is the single source of truth from which both client and server code is generated.

### Service Definition

service FaceLabService {
  rpc SubmitRequest    (SubmitRequestInput)    returns (SubmitRequestOutput);
  rpc GetRequestStatus (RequestIdInput)        returns (RequestStatusOutput);
  rpc GetImageResult   (ImageIdInput)          returns (ImageResultOutput);
}

### RPCs

| RPC | Purpose |
|-----|---------|
| SubmitRequest | Uploads a batch of images to Blob Storage and creates DB rows |
| GetRequestStatus | Returns aggregate + per-image FSM states |
| GetImageResult | Returns the detection result JSON for a single image |

### Message Types

SubmitRequestInput
- user_id      : string
- images       : repeated bytes
- filenames    : repeated string

SubmitRequestOutput
- request_id   : string
- image_ids    : repeated string
- status       : string

RequestIdInput
- request_id   : string

RequestStatusOutput
- request_id   : string
- user_id      : string
- status       : string
- total        : int32
- completed    : int32
- failed       : int32
- images       : repeated ImageState

ImageState
- image_id     : string
- filename     : string
- state        : string
- attempts     : int32
- created_at   : string
- updated_at   : string

ImageIdInput
- image_id     : string

ImageResultOutput
- image_id     : string
- filename     : string
- state        : string
- result_json  : string
- error        : string

### Why Protobuf

- Contract-first: the .proto file is the single source of truth.
- Strong typing: every field has a declared type; mismatches fail at compile time.
- Efficient wire format: binary, more compact than JSON.
- Backward compatibility: new fields can be added without breaking old clients.
- Language neutrality: same .proto could generate clients in any language.
- Automatic code generation: no manual serialization logic.

### Field Numbers

The numbers after each field (= 1, = 2, ...) are wire identifiers, not ordering. They must never change once deployed, or clients and servers will disagree on the schema. If a field is removed, its number must be marked as reserved.

---

## Project Structure

dsa-lab1-grpc/
  .env                          secrets (PostgreSQL DSN, Blob connection string) — gitignored
  .gitignore
  requirements.txt
  server.py                     gRPC server entry point
  generate_stubs.sh             regenerates stubs from .proto and fixes imports
  protos/
    face_service.proto          the Protobuf contract
  generated/                    auto-generated by grpc_tools.protoc
    __init__.py
    face_service_pb2.py         message classes
    face_service_pb2_grpc.py    Servicer base + Stub classes
  app/
    __init__.py
    settings.py                 loads .env
    db.py                       asyncpg pool (lazy init, SSL for Azure)
    repository.py               DB queries (create, read, update)
    blob_storage.py             Blob upload helper
    grpc_server.py              FaceLabServicer + serve()
  client/
    __init__.py
    grpc_cli.py                 CLI client with submit / status / result commands

---

## Requirements

- Python 3.12
- grpcio 1.68.0
- grpcio-tools 1.68.0
- protobuf 5.29.6 (must match grpcio-tools runtime)
- asyncpg 0.30.0
- azure-storage-blob 12.23.1
- azure-core 1.31.0
- aiohttp 3.10.11
- python-dotenv 1.0.1

Version matching note: The Protobuf gencode version embedded in the generated stubs must be compatible with the installed protobuf runtime. If you see a VersionError, run:

pip install --force-reinstall "protobuf>=5.29,<6" "grpcio>=1.68,<1.70" "grpcio-tools>=1.68,<1.70"

then regenerate the stubs.

---

## Environment Variables

Create a .env file at the project root:

POSTGRES_HOST=dsa-lab1-pg.postgres.database.azure.com
POSTGRES_PORT=5432
POSTGRES_DB=facelab
POSTGRES_USER=pgadmin
POSTGRES_PASSWORD=your-password
BLOB_CONNECTION_STRING=DefaultEndpointsProtocol=https;AccountName=dsalab1;AccountKey=...;EndpointSuffix=core.windows.net
BLOB_CONTAINER_NAME=incoming-images
GRPC_PORT=50051

.env is gitignored. Never commit real credentials.

---

## Generating the gRPC Stubs

The stubs in generated/ are produced from protos/face_service.proto using grpc_tools.protoc. Regenerate them whenever the .proto file changes.

Run:

./generate_stubs.sh

Or manually:

mkdir -p generated
touch generated/__init__.py

python -m grpc_tools.protoc \
  -I./protos \
  --python_out=./generated \
  --grpc_python_out=./generated \
  ./protos/face_service.proto

sed -i 's/^import face_service_pb2 as face__service__pb2/from . import face_service_pb2 as face__service__pb2/' \
    generated/face_service_pb2_grpc.py

The sed line fixes a known import bug in the generated file: protoc produces a flat import that fails inside a package. Adding the leading dot (from . import) makes it a relative import.

---

## Running the Server

### 1. Install dependencies

python3.12 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt


### 2. Start the server

python server.py

Expected output:

2026-10-13 21:49:44 [INFO] gRPC server listening on port 50051

The server keeps running until Ctrl+C.

---

## Running the Client

Open a second terminal:

cd dsa-lab1-grpc
source .venv/bin/activate

### submit — send images to the server

python -m client.grpc_cli submit amir images/glasses.jpeg images/mask.jpeg

Example output:

Request submitted
   request_id: 7a4e66f6-562a-4066-928b-083adac25ab2
   image_ids:  ['8e7bba7d-819f-4431-ad66-8c9ade4ab85b', 'a2e75ad5-694e-4c41-ad10-d8e391bc9635']
   status:     pending

### status — check request status

python -m client.grpc_cli status 7a4e66f6-562a-4066-928b-083adac25ab2

Example output (after ~30-60 seconds):

Request 7a4e66f6-562a-4066-928b-083adac25ab2
  user:       amir
  status:     done
  completed:  2/2  (failed: 0)
  images:
    - 8e7bba7d-819f-4431-ad66-8c9ade4ab85b [q7 ResultsReady] glasses.jpg
    - a2e75ad5-694e-4c41-ad10-d8e391bc9635 [q7 ResultsReady] mask.jpg

### result — fetch the detection result

python -m client.grpc_cli result 8e7bba7d-819f-4431-ad66-8c9ade4ab85b

Example output:

Image 8e7bba7d-819f-4431-ad66-8c9ade4ab85b
  filename: glasses.jpg
  state:    q7 ResultsReady
  result:
[
  {
    "glasses": "Sunglasses",
    "glasses_ro": "Ochelari de soare",
    "mask": "noMask",
    "mask_ro": "noMask",
    "blur": "low",
    "blur_ro": "joasa",
    "exposure": "goodExposure",
    "exposure_ro": "bunaExpunere",
    "quality": "medium",
    "quality_ro": "Mediu",
    "mask_confidence": 0.0
  }
]

---

## End-to-End Flow (gRPC -> Azure)

1. Client calls SubmitRequest via gRPC.
2. gRPC server generates a UUID per image.
3. gRPC server uploads each image to Blob Storage as {image_id}.jpg.
4. gRPC server inserts a DB row per image with state 'q1 Queued'.
5. Event Grid fires a BlobCreated event for each blob.
6. Event Grid routes the event to Service Bus.
7. The Azure Function worker (running on Azure, timer every 30s) consumes one message.
8. The worker downloads the image, validates the format, calls Azure AI Face, then Azure Translator.
9. The worker updates PostgreSQL (state 'q7 ResultsReady', result_json populated).
10. Client polls GetRequestStatus until completed == total.
11. Client calls GetImageResult and receives the JSON with translated _ro fields.

---

## FSM States

The gRPC interface operates on the same FSM defined in Part 0 of the lab.

| State | Meaning |
|-------|---------|
| q1 Queued | Set by the gRPC server on submit |
| q2 Sending | Set by the Azure Function worker |
| q4 SingleFaceDetected | One face found |
| q5 MultipleFacesDetected | Two or more faces |
| q6 NoFaceDetected | Zero faces (valid outcome) |
| q7 ResultsReady | Result saved |
| q9 Retry | Transient error |
| q10 Failed | Permanent error |

---

## Error Handling

| Error | Behavior |
|-------|----------|
| Invalid UUID in request | gRPC StatusCode.INVALID_ARGUMENT |
| Request or image not found | gRPC StatusCode.NOT_FOUND |
| Empty image bytes | gRPC StatusCode.INVALID_ARGUMENT |
| Blob upload failure | gRPC StatusCode.INTERNAL |
| Other server errors | gRPC StatusCode.INTERNAL |

---

## Common Issues and Fixes

Issue: ModuleNotFoundError: No module named 'face_service_pb2'
Cause: protoc generated a flat import that doesn't work inside a package.
Fix: Edit generated/face_service_pb2_grpc.py and change the first import line to:
     from . import face_service_pb2 as face__service__pb2
     Or run ./generate_stubs.sh which does this automatically.

Issue: google.protobuf.runtime_version.VersionError
Cause: Mismatch between protobuf gencode and runtime versions.
Fix: Run:
     pip install --force-reinstall "protobuf>=5.29,<6" "grpcio>=1.68,<1.70" "grpcio-tools>=1.68,<1.70"
     ./generate_stubs.sh

Issue: UNAVAILABLE: failed to connect to all addresses
Cause: gRPC server is not running.
Fix: Start it in another terminal: python server.py

Issue: Missing environment variable: POSTGRES_HOST
Cause: .env not loaded.
Fix: Ensure .env exists at project root with all variables.

Issue: password authentication failed
Cause: Wrong PostgreSQL password in .env.
Fix: Reset it in Azure Portal and update .env.

Issue: FileNotFoundError: images/glasses.jpg
Cause: Wrong file path.
Fix: Use an absolute path or run from the project root.

---

## Related Repositories

| Repo | Purpose |
|------|---------|
| dsa-lab1-api | FastAPI + REST API on Azure App Service (Parts 1 and 2) |
| dsa-lab1-worker-v2 | Azure Function worker (30s timer, consumes Service Bus) |
| dsa-lab1-grpc | This project — gRPC server and CLI client (Part 3, Option D) |

---

## Formal Specification (Part 0)

M = (Q, Sigma, delta, q0, F)

q0 = Idle
F  = {Delivered, Failed, Cancelled}

The images.state column in PostgreSQL stores the current FSM state of every image and is updated by the Azure Function worker.

---

## Why Part 3 Option D

The lab offers two options for Part 3:
- Option C: gRPC + state storage
- Option D: gRPC + additional processing

This project satisfies Option D, since the additional processing step (translation via Azure Translator, from Part 2 Option B) is preserved end-to-end. Every result returned through the gRPC GetImageResult RPC includes both the original English labels and their Romanian counterparts (_ro fields).

---

## License

Laboratory work — Kaunas University of Technology, 2026.