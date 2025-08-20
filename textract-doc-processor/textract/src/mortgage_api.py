from fastapi import FastAPI, File, UploadFile, HTTPException, Form
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import os
import json
import uuid
from datetime import datetime
from typing import Dict, List, Optional
from dotenv import load_dotenv
from mortgage_document_classifier import MortgageDocumentClassifier, DocumentType, ExtractedField
from supabase_simplified_manager import SupabaseSimplifiedManager

# Load environment variables from .env file
load_dotenv()

# Initialize the classifier and simplified Supabase storage
classifier = MortgageDocumentClassifier()
storage = SupabaseSimplifiedManager()

# Fallback in-memory storage (used if Supabase fails)
applications_db = {}  # application_id -> application_data
documents_db = {}     # application_id -> list of documents

app = FastAPI(title="Mortgage Document Processing API")

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/v1/mortgage/start-application")
async def start_mortgage_application():
    """
    Start a new mortgage application and return application ID
    """
    application_id = str(uuid.uuid4())
    
    try:
        storage.create_application(application_id)
    except Exception as e:
        print(f"Warning: Could not save to Supabase: {e}")
        # Fallback to in-memory storage if Supabase fails
        applications_db[application_id] = {
            "application_id": application_id,
            "created_at": datetime.now().isoformat(),
            "status": "document_upload",
            "required_fields": {
                "full_legal_name": {"status": "missing", "source_documents": ["passport", "drivers_license", "pr_card"]},
                "date_of_birth": {"status": "missing", "source_documents": ["passport", "drivers_license", "pr_card", "birth_certificate"]},
                "current_address": {"status": "missing", "source_documents": ["utility_bill", "lease_agreement", "government_correspondence"]},
                "city_province_postal": {"status": "missing", "source_documents": ["utility_bill", "lease_agreement", "government_correspondence"]},
                "marital_status": {"status": "missing", "source_documents": ["marriage_certificate", "divorce_decree", "separation_agreement"]},
                "residency_status": {"status": "missing", "source_documents": ["passport", "pr_card", "citizenship_certificate", "work_permit", "study_permit"]}
            },
            "extracted_data": {},
            "uploaded_documents": []
        }
        documents_db[application_id] = []
    
    return JSONResponse(status_code=200, content={
        "application_id": application_id,
        "message": "Mortgage application started successfully",
        "next_step": "Upload required documents"
    })

@app.post("/v1/mortgage/upload-document")
async def upload_document(
    application_id: str = Form(...),
    file: UploadFile = File(...)
):
    """
    Upload and process a document for a mortgage application
    """
    # Try to get application from Supabase first
    application = storage.get_application(application_id)
    if not application:
        # Fallback to in-memory storage
        if application_id not in applications_db:
            raise HTTPException(status_code=404, detail="Application not found")
        application = applications_db[application_id]
    
    # Save uploaded file temporarily
    file_path = f"temp_{application_id}_{file.filename}"
    with open(file_path, "wb") as buffer:
        content = await file.read()
        buffer.write(content)
    
    try:
        # Classify and extract fields from document
        classification_result = classifier.classify_document(file_path)
        
        # Store document information
        document_info = {
            "document_id": str(uuid.uuid4()),
            "filename": file.filename,
            "document_type": classification_result.document_type.value,
            "confidence": classification_result.confidence,
            "uploaded_at": datetime.now().isoformat(),
                            "extracted_fields": [
                    {
                        "field_name": field.field_name,
                        "value": field.value,
                        "confidence": field.confidence,
                        "source_document": field.source_document
                    }
                    for field in classification_result.extracted_fields
                ]
        }
        
        # Try to save to Supabase first
        try:
            # Add textract response to document info
            document_info["textract_response"] = classification_result.raw_textract_response
            storage.add_document(application_id, document_info)
            
        except Exception as e:
            print(f"Warning: Could not save to Supabase: {e}")
            # Fallback to in-memory storage
            documents_db[application_id].append(document_info)
            applications_db[application_id]["uploaded_documents"].append(document_info)
            for field in classification_result.extracted_fields:
                applications_db[application_id]["extracted_data"][field.field_name] = {
                    "value": field.value,
                    "source_document": field.source_document,
                    "confidence": field.confidence
                }
        
        # Required fields status is automatically updated by database triggers
        
        return JSONResponse(status_code=200, content={
            "application_id": application_id,
            "document_processed": True,
            "document_type": classification_result.document_type.value,
            "textract_response": classification_result.raw_textract_response,
            "extracted_fields": document_info["extracted_fields"],
            "message": f"Document processed successfully. Textract identified it as: {classification_result.raw_textract_response}"
        })
        
    except Exception as e:
        import traceback
        error_details = traceback.format_exc()
        print(f"❌ Error processing document: {str(e)}")
        print(f"❌ Full traceback: {error_details}")
        raise HTTPException(status_code=500, detail=f"Error processing document: {str(e)}")
    
    finally:
        # Clean up temporary file
        if os.path.exists(file_path):
            os.remove(file_path)

@app.post("/v1/mortgage/upload-multiple-documents")
async def upload_multiple_documents(
    application_id: str = Form(...),
    files: List[UploadFile] = File(...)
):
    """
    Upload and process multiple documents for a mortgage application
    """
    # Try to get application from Supabase first
    application = storage.get_application(application_id)
    if not application:
        # Fallback to in-memory storage
        if application_id not in applications_db:
            raise HTTPException(status_code=404, detail="Application not found")
        application = applications_db[application_id]
    
    results = []
    
    for file in files:
        # Save uploaded file temporarily
        file_path = f"temp_{application_id}_{file.filename}"
        with open(file_path, "wb") as buffer:
            content = await file.read()
            buffer.write(content)
        
        try:
            # Classify and extract fields from document
            classification_result = classifier.classify_document(file_path)
            
            # Store document information
            document_info = {
                "document_id": str(uuid.uuid4()),
                "filename": file.filename,
                "document_type": classification_result.document_type.value,
                "confidence": classification_result.confidence,
                "uploaded_at": datetime.now().isoformat(),
                            "extracted_fields": [
                {
                    "field_name": field.field_name,
                    "value": field.value,
                    "confidence": field.confidence,
                    "source_document": field.source_document
                }
                for field in classification_result.extracted_fields
            ]
            }
            
            # Try to save to Supabase first
            try:
                # Add textract response to document info
                document_info["textract_response"] = classification_result.raw_textract_response
                storage.add_document(application_id, document_info)
                
            except Exception as e:
                print(f"Warning: Could not save to Supabase: {e}")
                # Fallback to in-memory storage
                documents_db[application_id].append(document_info)
                applications_db[application_id]["uploaded_documents"].append(document_info)
                for field in classification_result.extracted_fields:
                    applications_db[application_id]["extracted_data"][field.field_name] = {
                        "value": field.value,
                        "source_document": field.source_document,
                        "confidence": field.confidence
                    }
            
            results.append({
                "filename": file.filename,
                "document_type": classification_result.document_type.value,
                "extracted_fields": document_info["extracted_fields"],
                "textract_response": classification_result.raw_textract_response,
                "status": "success"
            })
            
        except Exception as e:
            results.append({
                "filename": file.filename,
                "status": "error",
                "error": str(e)
            })
        
        finally:
            # Clean up temporary file
            if os.path.exists(file_path):
                os.remove(file_path)
    
    return JSONResponse(status_code=200, content={
        "application_id": application_id,
        "documents_processed": len(results),
        "results": results,
        "message": f"Processed {len(results)} documents successfully"
    })

@app.get("/v1/mortgage/application-status/{application_id}")
async def get_application_status(application_id: str):
    """
    Get application status, missing fields, and missing documents for returning users
    """
    # Try to get application from Supabase first
    application = storage.get_application(application_id)
    if not application:
        # Fallback to in-memory storage
        if application_id not in applications_db:
            raise HTTPException(status_code=404, detail="Application not found")
        application = applications_db[application_id]
    
    # Calculate required fields and documents
    try:
        print(f"🔍 Getting data from Supabase for app: {application_id}")
        required_fields = storage.get_required_fields(application_id)
        missing_documents_data = storage.get_missing_documents(application_id)
        completion_percentage = storage.calculate_completion_percentage(application_id)
        print(f"✅ Supabase data retrieved - Required fields: {len(required_fields)}")
        print(f"✅ Missing documents data: {missing_documents_data}")
        
        # Convert the new structure to the old format for backward compatibility
        missing_documents = []
        for field_data in missing_documents_data:
            missing_documents.extend(field_data['missing_documents'])
    except Exception as e:
        print(f"Warning: Could not get data from Supabase: {e}")
        print(f"🔄 Falling back to in-memory calculations for app: {application_id}")
        # Fallback to in-memory calculations
        required_fields = _get_missing_fields(application_id)
        missing_documents = _get_missing_documents(application_id)
        completion_percentage = _calculate_completion_percentage(application_id)
        print(f"📊 In-memory data - Required fields: {len(required_fields)}")
        print(f"📊 Missing documents: {missing_documents}")
    
    # Get extracted fields from storage
    try:
        extracted_fields = storage.get_extracted_fields(application_id)
        print(f"📊 Extracted fields from Supabase: {len(extracted_fields)}")
    except Exception as e:
        print(f"Warning: Could not get extracted fields from Supabase: {e}")
        # Fallback to in-memory extracted data
        extracted_fields = []
        if "extracted_data" in application:
            for field_name, field_data in application["extracted_data"].items():
                extracted_fields.append({
                    "field_name": field_name,
                    "value": field_data["value"],
                    "confidence": field_data["confidence"],
                    "source_document": field_data["source_document"]
                })
        print(f"📊 In-memory extracted fields: {len(extracted_fields)}")
    
    return JSONResponse(status_code=200, content={
        "application_id": application_id,
        "status": application["status"],
        "created_at": application["created_at"],
        "extracted_fields": extracted_fields,
        "uploaded_documents": [
            {
                "document_type": doc["document_type"],
                "filename": doc["filename"],
                "uploaded_at": doc["uploaded_at"]
            }
            for doc in application["uploaded_documents"]
        ],
        "required_fields": required_fields,
        "missing_documents": missing_documents,
        "missing_documents_by_field": missing_documents_data if 'missing_documents_data' in locals() else [],
        "completion_percentage": completion_percentage
    })

@app.get("/v1/mortgage/required-documents/{application_id}")
async def get_required_documents(application_id: str):
    """
    Get list of required documents for the application
    """
    # Try to get application from Supabase first
    application = storage.get_application(application_id)
    if not application:
        # Fallback to in-memory storage
        if application_id not in applications_db:
            raise HTTPException(status_code=404, detail="Application not found")
        application = applications_db[application_id]
    
    try:
        missing_documents = storage.get_missing_documents(application_id)
    except Exception as e:
        print(f"Warning: Could not get missing documents from Supabase: {e}")
        # Fallback to in-memory calculation
        missing_documents = _get_missing_documents(application_id)
    
    return JSONResponse(status_code=200, content={
        "application_id": application_id,
        "required_documents": missing_documents,
        "message": "Upload these documents to complete your application"
    })

def _update_required_fields_status(application_id: str):
    """
    Update the status of required fields based on extracted data
    """
    # Try to get application from Supabase first
    application = storage.get_application(application_id)
    if not application:
        # Fallback to in-memory storage
        if application_id not in applications_db:
            print(f"Warning: Application {application_id} not found in either Supabase or in-memory storage")
            return
        application = applications_db[application_id]
    
    extracted_data = application["extracted_data"]
    
    # Map extracted fields to required fields
    field_mapping = {
        "FULL_NAME": "full_legal_name",
        "PASSPORT_NUMBER": "passport_number",
        "LICENSE_NUMBER": "license_number",
        "DATE_OF_BIRTH": "date_of_birth",
        "ADDRESS": "current_address",
        "PROPERTY_ADDRESS": "current_address",
        "SPOUSE_NAME": "spouse_name",
        "ACCOUNT_HOLDER_NAME": "account_holder_name",
        "ACCOUNT_NUMBER": "account_number",
        "BANK_NAME": "bank_name",
        "CLOSING_BALANCE": "closing_balance"
    }
    
    for extracted_field, value in extracted_data.items():
        if extracted_field in field_mapping:
            required_field = field_mapping[extracted_field]
            if required_field in application["required_fields"]:
                application["required_fields"][required_field]["status"] = "completed"

def _get_missing_fields(application_id: str) -> List[Dict]:
    """
    Get list of all required fields with their status
    """
    application = applications_db[application_id]
    required_fields = []
    
    for field_name, field_info in application["required_fields"].items():
        required_fields.append({
            "field_name": field_name,
            "status": field_info["status"],
            "source_documents": field_info["source_documents"]
        })
    
    return required_fields

def _get_missing_documents(application_id: str) -> List[str]:
    """
    Get list of missing document types - only return document types where required fields are still missing
    """
    application = applications_db[application_id]
    uploaded_doc_types = [doc["document_type"] for doc in application["uploaded_documents"]]
    
    # Get missing fields to determine which document types are still needed
    missing_fields = []
    for field_name, field_info in application["required_fields"].items():
        if field_info["status"] == "missing":
            missing_fields.append(field_name)
    
    # Define which document types can provide which fields
    field_to_documents = {
        "full_legal_name": ["passport", "drivers_license", "pr_card"],
        "date_of_birth": ["passport", "drivers_license", "pr_card", "birth_certificate"],
        "current_address": ["utility_bill", "lease_agreement", "government_correspondence"],
        "city_province_postal": ["utility_bill", "lease_agreement", "government_correspondence"],
        "marital_status": ["marriage_certificate", "divorce_decree", "separation_agreement"],
        "residency_status": ["passport", "pr_card", "citizenship_certificate", "work_permit", "study_permit"],
        "employee_name": ["earnings_statement", "pay_stub"],
        "employer_name": ["earnings_statement", "pay_stub"],
        "gross_pay": ["earnings_statement", "pay_stub"],
        "net_pay": ["earnings_statement", "pay_stub"],
        "account_holder_name": ["bank_statement"],
        "account_number": ["bank_statement"],
        "bank_name": ["bank_statement"],
        "closing_balance": ["bank_statement"]
    }
    
    # Find document types needed for missing fields
    document_types_needed = set()
    for field_name in missing_fields:
        if field_name in field_to_documents:
            document_types_needed.update(field_to_documents[field_name])
    
    # Only return document types that haven't been uploaded AND are still needed
    missing_docs = list(document_types_needed - set(uploaded_doc_types))
    return missing_docs

def _calculate_completion_percentage(application_id: str) -> float:
    """
    Calculate application completion percentage
    """
    application = applications_db[application_id]
    total_fields = len(application["required_fields"])
    completed_fields = sum(1 for field in application["required_fields"].values() if field["status"] == "completed")
    
    return round((completed_fields / total_fields) * 100, 2)

@app.get("/health")
async def health_check():
    """
    Health check endpoint
    """
    return {"status": "healthy", "message": "Mortgage Document Processing API is running"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=3001)
