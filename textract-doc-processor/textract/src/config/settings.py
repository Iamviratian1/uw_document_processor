import os
from dotenv import load_dotenv

load_dotenv()

AWS_REGION = os.getenv("AWS_REGION")
AWS_BUCKET_NAME = os.getenv("AWS_BUCKET_NAME")
AWS_ROLE_ARN = os.getenv("ROLE_ARN")
MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE")) * 1024 * 1024  # Convert MB to bytes
SNS_TOPIC_ARN = os.getenv("SNS_ARN")
SQS_QUEUE_URL = os.getenv("SQS_URL")
ALLOWED_ORIGINS = os.getenv("ALLOWED_ORIGINS").split(",")