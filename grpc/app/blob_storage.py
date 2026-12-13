"""
app/blob_storage.py
Upload images to Azure Blob Storage.
"""
from azure.storage.blob.aio import BlobServiceClient

from app.settings import settings


async def upload_to_blob(
    blob_name: str,
    data: bytes,
    content_type: str = "image/jpeg",
) -> str:
    """
    Upload bytes to Azure Blob Storage.
    Returns the full blob URL.
    """
    blob_service = BlobServiceClient.from_connection_string(
        settings.BLOB_CONNECTION_STRING
    )
    async with blob_service:
        blob_client = blob_service.get_blob_client(
            container=settings.BLOB_CONTAINER_NAME, blob=blob_name,
        )
        await blob_client.upload_blob(
            data,
            overwrite=True,
            content_type=content_type,
        )
        return blob_client.url