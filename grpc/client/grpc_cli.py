"""
client/grpc_cli.py
CLI client for the FaceLabService gRPC server.

Usage:
  python -m client.grpc_cli submit <user_id> <image1.jpg> [image2.jpg ...]
  python -m client.grpc_cli status <request_id>
  python -m client.grpc_cli result <image_id>
"""
import sys
import json
from pathlib import Path

import grpc

from generated import face_service_pb2 as pb
from generated import face_service_pb2_grpc as pb_grpc


DEFAULT_TARGET = "localhost:50051"


def get_stub(target: str = DEFAULT_TARGET):
    channel = grpc.insecure_channel(target)
    return pb_grpc.FaceLabServiceStub(channel)


def cmd_submit(args):
    if len(args) < 2:
        print("Usage: submit <user_id> <image1.jpg> [image2.jpg ...]")
        sys.exit(1)

    user_id = args[0]
    file_paths = args[1:]

    images = []
    filenames = []
    for path in file_paths:
        with open(path, "rb") as f:
            images.append(f.read())
        filenames.append(Path(path).name)

    stub = get_stub()
    resp = stub.SubmitRequest(pb.SubmitRequestInput(
        user_id=user_id,
        images=images,
        filenames=filenames,
    ))

    print(f"✅ Request submitted")
    print(f"   request_id: {resp.request_id}")
    print(f"   image_ids:  {list(resp.image_ids)}")
    print(f"   status:     {resp.status}")


def cmd_status(args):
    if len(args) < 1:
        print("Usage: status <request_id>")
        sys.exit(1)

    stub = get_stub()
    resp = stub.GetRequestStatus(pb.RequestIdInput(request_id=args[0]))

    print(f"Request {resp.request_id}")
    print(f"  user:       {resp.user_id}")
    print(f"  status:     {resp.status}")
    print(f"  completed:  {resp.completed}/{resp.total}  (failed: {resp.failed})")
    print(f"  images:")
    for img in resp.images:
        print(f"    - {img.image_id} [{img.state}] {img.filename}")


def cmd_result(args):
    if len(args) < 1:
        print("Usage: result <image_id>")
        sys.exit(1)

    stub = get_stub()
    resp = stub.GetImageResult(pb.ImageIdInput(image_id=args[0]))

    print(f"Image {resp.image_id}")
    print(f"  filename: {resp.filename}")
    print(f"  state:    {resp.state}")
    if resp.error:
        print(f"  error:    {resp.error}")
    else:
        try:
            result = json.loads(resp.result_json)
            print(f"  result:")
            print(json.dumps(result, indent=2, ensure_ascii=False))
        except json.JSONDecodeError:
            print(f"  result (raw): {resp.result_json}")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1]
    args = sys.argv[2:]

    if cmd == "submit":
        cmd_submit(args)
    elif cmd == "status":
        cmd_status(args)
    elif cmd == "result":
        cmd_result(args)
    else:
        print(f"Unknown command: {cmd}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()