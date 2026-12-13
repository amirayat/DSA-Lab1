"""
app/grpc_server.py
gRPC server implementation for the FaceLabService.

The three RPCs:
  SubmitRequest      — uploads images to Blob + creates DB rows (write path)
  GetRequestStatus   — reads aggregate + per-image status from PostgreSQL
  GetImageResult     — reads result_json from PostgreSQL
"""
import json
import logging
from concurrent import futures
from uuid import UUID, uuid4

import grpc

from generated import face_service_pb2 as pb
from generated import face_service_pb2_grpc as pb_grpc

from app.repository import create_request, create_image, get_request, get_image
from app.blob_storage import upload_to_blob


class FaceLabServicer(pb_grpc.FaceLabServiceServicer):
    """Implementation of the FaceLabService RPCs."""

    async def SubmitRequest(self, request, context):
        """
        Upload a batch of images to Blob Storage.
        Create one DB row per image (state='q1 Queued').
        Event Grid will automatically pick up each blob and enqueue a message.
        """
        try:
            user_id = request.user_id or "anonymous"
            images = list(request.images)
            filenames = list(request.filenames) or [
                f"image_{i}.jpg" for i in range(len(images))
            ]

            if not images:
                context.abort(grpc.StatusCode.INVALID_ARGUMENT, "No images provided")

            logging.info(
                f"SubmitRequest: user={user_id}, images={len(images)}"
            )

            # 1. Create the request row
            request_id = await create_request(user_id=user_id, total=len(images))

            image_ids = []
            for i, image_bytes in enumerate(images):
                if not image_bytes:
                    logging.warning(f"Skipping empty image at index {i}")
                    continue

                # 2. Generate a UUID for this image
                image_id = uuid4()
                blob_name = f"{image_id}.jpg"

                # 3. Upload to Blob Storage
                blob_url = await upload_to_blob(
                    blob_name=blob_name,
                    data=image_bytes,
                    content_type="image/jpeg",
                )

                # 4. Insert DB row
                await create_image(
                    image_id=image_id,
                    request_id=request_id,
                    filename=filenames[i] if i < len(filenames) else "unknown.jpg",
                    blob_url=blob_url,
                    state="q1 Queued",
                )

                image_ids.append(str(image_id))
                logging.info(f"  uploaded image_id={image_id}")

            return pb.SubmitRequestOutput(
                request_id=str(request_id),
                image_ids=image_ids,
                status="pending",
            )

        except Exception as e:
            logging.exception("SubmitRequest failed")
            context.abort(grpc.StatusCode.INTERNAL, str(e))

    async def GetRequestStatus(self, request, context):
        """Return the request row and per-image FSM states."""
        try:
            request_uuid = UUID(request.request_id)
        except (ValueError, AttributeError):
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Invalid request_id")

        req = await get_request(request_uuid)
        if req is None:
            context.abort(grpc.StatusCode.NOT_FOUND, "Request not found")

        image_states = [
            pb.ImageState(
                image_id=str(img["id"]),
                filename=img["filename"],
                state=img["state"],
                attempts=img["attempts"],
                created_at=img["created_at"].isoformat(),
                updated_at=img["updated_at"].isoformat(),
            )
            for img in req["images"]
        ]

        return pb.RequestStatusOutput(
            request_id=str(req["id"]),
            user_id=req["user_id"],
            status=req["status"],
            total=req["total"],
            completed=req["completed"],
            failed=req["failed"],
            images=image_states,
        )

    async def GetImageResult(self, request, context):
        """Return the stored result JSON for a single image."""
        try:
            image_uuid = UUID(request.image_id)
        except (ValueError, AttributeError):
            context.abort(grpc.StatusCode.INVALID_ARGUMENT, "Invalid image_id")

        img = await get_image(image_uuid)
        if img is None:
            context.abort(grpc.StatusCode.NOT_FOUND, "Image not found")

        result_json = img.get("result_json")
        if isinstance(result_json, (dict, list)):
            result_json = json.dumps(result_json, ensure_ascii=False)
        elif result_json is None:
            result_json = "[]"

        return pb.ImageResultOutput(
            image_id=str(img["id"]),
            filename=img["filename"],
            state=img["state"],
            result_json=result_json,
            error=img["error"] or "",
        )


async def serve(port: int) -> grpc.aio.Server:
    """
    Start the async gRPC server.
    Returns the server instance so the caller can await server.wait_for_termination().
    """
    server = grpc.aio.server(
        futures.ThreadPoolExecutor(max_workers=10),
        options=[
            ("grpc.max_receive_message_length", 50 * 1024 * 1024),  # 50 MB
            ("grpc.max_send_message_length", 50 * 1024 * 1024),
        ],
    )
    pb_grpc.add_FaceLabServiceServicer_to_server(FaceLabServicer(), server)
    server.add_insecure_port(f"[::]:{port}")

    await server.start()
    logging.info(f"✅ gRPC server listening on port {port}")
    return server