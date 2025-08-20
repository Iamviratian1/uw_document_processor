# main.py
from fastapi import FastAPI, File, UploadFile, HTTPException, Form, Depends
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer
import json
from typing import Optional

from models.queries import QueriesObject
from document_processor import DocumentProcessor
from utils.helper_functions import (
    check_file_exists_in_s3,
    upload_file_to_s3,
    is_valid_queries_object
)
from config.settings import (
    AWS_BUCKET_NAME,
    AWS_ROLE_ARN,
    AWS_REGION,
    MAX_FILE_SIZE,
    ALLOWED_ORIGINS
)

# Bearer token validation setup
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")
app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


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


@app.post("/v1/aws/qna")
async def upload_files_simple_query(file: UploadFile = File(...), query: str = Form(...), current_user: Optional[dict] = Depends(get_current_user)):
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
async def upload_files_build_query(file: UploadFile = File(...), query: str = Form(...), current_user: Optional[dict] = Depends(get_current_user)):
    """
    Freestyle communication
    """
    try:
        queries = []

        query = {"Text": query, "Alias": "DOCUMENT_QUERY"}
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
