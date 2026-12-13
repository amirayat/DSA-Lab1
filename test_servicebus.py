import os
from azure.servicebus import ServiceBusClient, ServiceBusMessage

QUEUE_NAME = "image-processing-queue"

def send_and_receive():
    connection_str = os.environ.get("SERVICE_BUS_CONNECTION_STRING")
    if not connection_str:
        raise ValueError("Missing environment variable: SERVICE_BUS_CONNECTION_STRING")

    with ServiceBusClient.from_connection_string(connection_str) as client:
        # --- SENDER ---
        with client.get_queue_sender(QUEUE_NAME) as sender:
            message = ServiceBusMessage("Hello from FaceLab test!")
            sender.send_messages(message)
            print("✅ Message sent successfully")

        # --- RECEIVER ---
        with client.get_queue_receiver(QUEUE_NAME) as receiver:
            received = receiver.receive_messages(max_wait_time=5)
            for msg in received:
                print(f"✅ Message received: {str(msg)}")
                receiver.complete_message(msg)
                print("✅ Message completed and removed from queue")

if __name__ == "__main__":
    send_and_receive()