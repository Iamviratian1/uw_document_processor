from fastapi import FastAPI, File, Depends, UploadFile, HTTPException, Form
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.middleware.cors import CORSMiddleware
import os
from typing import List, TypedDict, Dict, Optional
import json
import uvicorn
from fastapi.security import OAuth2PasswordBearer
import boto3
import time
from botocore.exceptions import ClientError
import asyncio
import re
import trp.trp2 as t2
from dotenv import load_dotenv
from aiobotocore.session import get_session
from pathlib import Path

# Get the current file's directory
current_dir = Path(__file__).parent
# Go up one level to find the .env file
env_path = current_dir.parent / ".env"
print(f"DEBUG: Looking for .env file at: {env_path}")
print(f"DEBUG: .env file exists: {env_path.exists()}")
load_dotenv(env_path)


class Query(TypedDict):
    Text: str
    Alias: str
    Pages: str


class QueriesObject(TypedDict):
    Queries: List[Query]


# Bearer token validation setup
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")


# Load environment variables
AWS_REGION = os.getenv("AWS_REGION", "us-east-1")
print(f"AWS_REGION: {AWS_REGION}")

MAX_FILE_SIZE = int(os.getenv("MAX_FILE_SIZE", "200")) * 1024 * 1024  # 200MB in bytes
AWS_BUCKET_NAME = os.getenv("S3_BUCKET")  # Use S3_BUCKET from .env
AWS_ROLE_ARN = os.getenv("ROLE_ARN", "arn:aws:iam::123456789012:role/TextractRole")  # Default value

# Debug environment variables
print(f"DEBUG: AWS_BUCKET_NAME = {AWS_BUCKET_NAME}")
print(f"DEBUG: ROLE_ARN = {AWS_ROLE_ARN}")
print(f"DEBUG: AWS_REGION = {AWS_REGION}")


def verify_token(token: str):
    if token == os.getenv("API_KEY"):
        return {"user": "public"}
    else:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token",
            headers={"WWW-Authenticate": "Bearer"},
        )


# Dependency to get current user using the token
async def get_current_user(token: str = Depends(oauth2_scheme)):
    return verify_token(token)


class DocumentProcessor:
    jobId = ''
    region_name = ''

    roleArn = ''
    bucket = ''
    document = ''

    sqsQueueUrl = ''
    snsTopicArn = ''
    processType = ''

    def __init__(self, role, bucket, document, region):
        self.roleArn = role
        self.bucket = bucket
        self.document = document
        self.region_name = region
        self.textract = None

    async def initialize_clients(self):
        # Initialize clients asynchronously
        session = get_session()
        async with session.create_client('textract', region_name=self.region_name) as textract_client:
            self.textract = textract_client

    async def close_clients(self):
        if self.textract:
            await self.textract.close()
            self.textract = None

    async def process_document(self, queriesConfig):
        """
        Start Document Analysis and Return Results
        """
        session = get_session()
        async with session.create_client('textract', region_name=self.region_name) as textract_client:

            # job_found = False
            start_time = time.time()
            response = await textract_client.start_document_analysis(
                DocumentLocation={'S3Object': {
                    'Bucket': self.bucket, 'Name': self.document}},
                FeatureTypes=["QUERIES"],
                QueriesConfig=queriesConfig
            )
            print('Processing type: Analysis')
            print('Start Job Id: ' + response['JobId'])
            end_time = time.time()
            elapsed_time = end_time - start_time

            print(f"Creating Job ID took {elapsed_time:.2f} seconds")
            start_time = time.time()
            results = await self.get_results(start_time,textract_client, response["JobId"])

            # await self.close_clients()
            # print(f'sessions of clients closed after requests: {response["JobId"]}')
            return results

    async def get_results(self, start_time,textract_client, job_id):
        """
        Parse Results From Textract
        """
        while True:
            response = await textract_client.get_document_analysis(JobId=job_id)
            status = response['JobStatus']
            if status in ['SUCCEEDED', 'FAILED']:
                break
            await asyncio.sleep(5)
        if status == 'FAILED':
            raise Exception("Document analysis failed")

        end_time = time.time()
        elapsed_time = end_time - start_time
        print(f"Textract Document Analysis took {elapsed_time:.2f} seconds")
        max_results = 1000
        pagination_token = None
        finished = False

        start_time = time.time()
        extracted_data = {
            "response": []
        }

        try:
            # all pages data have been extracted
            while finished is False:
                response = None
                # first page
                if pagination_token is None:
                    response = await textract_client.get_document_analysis(JobId=job_id, MaxResults=max_results)
                # page > 1
                else:
                    response = await textract_client.get_document_analysis(JobId=job_id, MaxResults=max_results, NextToken=pagination_token)
                if response and response["JobStatus"] == "SUCCEEDED":
                    print(response.keys())
                    print(f"JOB STATUS: {response['JobStatus']}")
                    d = t2.TDocumentSchema().load(response)
                    for page in d.pages:
                        query_answers = d.get_query_answers(page=page)
                        for answer in query_answers:
                            extracted_data["response"].append({
                                "alias": answer[1],
                                "text": answer[2]
                            })

                # still has more pages to go
                if 'NextToken' in response:
                    pagination_token = response['NextToken']
                else:
                    finished = True

            end_time = time.time()
            elapsed_time = end_time - start_time
            print(f"Textract Extract Results took {elapsed_time:.2f} seconds")
        except Exception as e:
            print(e)
        return extracted_data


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
    # Split by new lines, strip each line, and remove empty lines
    result = [line.strip()
              for line in input_string.splitlines() if line.strip()]
    return result


app = FastAPI()

@app.get("/health")
async def health_check():
    """
    Health check endpoint to verify the server is running
    """
    return {"status": "healthy", "message": "Textract API server is running", "port": 3000}

# CORS configuration for security if deploying cross-origin
app.add_middleware(
    CORSMiddleware,
    # pylint: disable=no-member
    allow_origins=os.getenv("ALLOWED_ORIGINS", "http://localhost:3000,http://localhost:3001,http://localhost:3002").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/v1/aws/qna")
async def upload_files_simple_query(file: UploadFile = File(...), query: str = Form(...)):
    """
    Queries as JSON Objects
    """
    try:
        payload: QueriesObject = json.loads(query)
        if not is_valid_queries_object(payload):
            return JSONResponse(status_code=400, content={"error": "incorrect payload format."})
        file_content = await file.read()
        file_size = len(file_content)
        file_name = file.filename

        if file_size >= MAX_FILE_SIZE:
            return JSONResponse(status_code=413, content={"error": f"file should be less than {MAX_FILE_SIZE / 1048576}MB"})
        else:
            # check if file is already uploaded to s3
            if not await check_file_exists_in_s3(AWS_BUCKET_NAME, file_name):
                upload_success = await upload_file_to_s3(file_content, file_name, AWS_BUCKET_NAME)
                if not upload_success:
                    return JSONResponse(status_code=500, content={"error": "File upload failed."})

            # Initiate Textract processing
            processor = DocumentProcessor(
                role=AWS_ROLE_ARN, bucket=AWS_BUCKET_NAME, document=file_name, region=AWS_REGION)
            result = await processor.process_document(payload)
            return JSONResponse(status_code=200, content={"result": result})

    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.detail})
    except Exception as e:
        print(e)
        return JSONResponse(status_code=500, content={"error": "An unexpected error occurred."})


@app.post("/v1/aws/qna/conversations")
async def upload_files_build_query(file: UploadFile = File(...), query: str = Form(...)):
    """
    Freestyle communication
    """
    try:
        queries = []

        query = {"Text": query, "Alias": "DOCUMENT_QUERY", "Pages": ["*"]}
        queries.append(query)
        payload: QueriesObject = {"Queries": queries}
        print(payload)
        if not is_valid_queries_object(payload):
            return JSONResponse(status_code=400, content={"error": "incorrect payload format."})
        file_content = await file.read()
        file_size = len(file_content)
        file_name = file.filename

        if file_size >= MAX_FILE_SIZE:
            return JSONResponse(status_code=413, content={"error": f"file should be less than {MAX_FILE_SIZE / 1048576}MB"})
        else:
            # check if file is already uploaded to s3
            if not await check_file_exists_in_s3(AWS_BUCKET_NAME, file_name):
                upload_success = await upload_file_to_s3(file_content, file_name, AWS_BUCKET_NAME)
                if not upload_success:
                    return JSONResponse(status_code=500, content={"error": "File upload failed."})

            # Initiate Textract processing
            processor = DocumentProcessor(
                role=AWS_ROLE_ARN, bucket=AWS_BUCKET_NAME, document=file_name, region=AWS_REGION)
            result = await processor.process_document(payload)
            return JSONResponse(status_code=200, content={"result": result})

    except HTTPException as e:
        return JSONResponse(status_code=e.status_code, content={"error": e.detail})
    except Exception as e:
        print(e)
        return JSONResponse(status_code=500, content={"error": "An unexpected error occurred."})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3000)
