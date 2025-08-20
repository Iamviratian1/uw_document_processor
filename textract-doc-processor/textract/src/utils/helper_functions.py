
from botocore.exceptions import ClientError
from config.aws_clients import s3_client
from config.settings import AWS_REGION
from typing import List, Dict
from aiobotocore.session import get_session

async def check_file_exists_in_s3(bucket_name, file_name):
    try:
        # Check if file exists in S3
        session = get_session()
        async with session.create_client('s3', region_name=AWS_REGION) as s3_client:
            await s3_client.head_object(Bucket=bucket_name, Key=file_name)
            print(f"File {file_name} already exists in {bucket_name}.")
            return True
    except ClientError as e:
        if e.response['Error']['Code'] == '404':
            # File does not exist
            return False
        else:
            # Other errors (permissions, etc.)
            print(f"Error checking file in S3: {e}")
            raise e


async def upload_file_to_s3(file_content, file_name, bucket_name):
    try:
        session = get_session()
        async with session.create_client('s3', region_name=AWS_REGION) as s3_client:
            # Upload file to S3
            await s3_client.put_object(
                Bucket=bucket_name,
                Key=file_name,
                Body=file_content
            )
            print(f"File {file_name} uploaded successfully to {bucket_name}.")
            return True
    except ClientError as e:
        print(f"Error uploading file to S3: {e}")
        return False


def is_valid_queries_object(obj: Dict) -> bool:
    """
    helper function to verify payload is in correct AWS Textract Format
    """
    # Step 1: Check if 'Queries' key exists and is a list
    if not isinstance(obj, dict) or "Queries" not in obj or not isinstance(obj["Queries"], list):
        return False

    # Step 2: Check each item in the 'Queries' list
    for query in obj["Queries"]:
        # Check if each query is a dictionary with 'Text' and 'Alias' keys
        if not isinstance(query, dict):
            return False
        if "Text" not in query or not isinstance(query["Text"], str):
            return False
        if "Alias" not in query or not isinstance(query["Alias"], str):
            return False

    # If all checks pass, the object is valid
    return True


def extract_queries(input_string: str) -> List[str]:
    """
    helper function to clean the user prompt from UI
    """
    # Split by new lines, strip each line, and remove empty lines
    result = [line.strip()
              for line in input_string.splitlines() if line.strip()]
    return result
