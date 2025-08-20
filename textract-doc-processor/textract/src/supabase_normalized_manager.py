import os
import json
from typing import Dict, List, Any, Optional
from datetime import datetime
from supabase import create_client, Client
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class SupabaseNormalizedManager:
    def __init__(self):
        self.supabase_url = os.getenv("SUPABASE_URL")
        self.supabase_key = os.getenv("SUPABASE_KEY")
        
        if not self.supabase_url or not self.supabase_key:
            raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in .env file")
        
        self.client: Client = create_client(self.supabase_url, self.supabase_key)
    
    def create_application(self, application_id: str) -> Dict:
        """Create a new application in Supabase"""
        try:
            # Create application record
            app_data = {
                "application_id": application_id,
                "created_at": datetime.now().isoformat(),
                "status": "document_upload",
                "completion_percentage": 0.0
            }
            
            result = self.client.table("applications").insert(app_data).execute()
            
            if result.data:
                # Initialize required fields for this application
                self._initialize_required_fields(application_id)
                return result.data[0]
            else:
                raise Exception("Failed to create application")
                
        except Exception as e:
            print(f"Error creating application: {e}")
            raise
    
    def _initialize_required_fields(self, application_id: str):
        """Initialize required fields for a new application"""
        try:
            # Call the database function to initialize required fields
            self.client.rpc('initialize_mortgage_required_fields', {'app_id': application_id}).execute()
        except Exception as e:
            print(f"Warning: Could not initialize required fields: {e}")
    
    def get_application(self, application_id: str) -> Optional[Dict]:
        """Get application by ID from Supabase"""
        try:
            result = self.client.table("applications").select("*").eq("application_id", application_id).execute()
            
            if result.data:
                app_data = result.data[0]
                
                # Get extracted fields for this application
                extracted_fields = self.get_extracted_fields(application_id)
                
                # Get required fields for this application
                required_fields = self.get_required_fields(application_id)
                
                # Get documents for this application
                documents = self.get_documents(application_id)
                
                # Build complete application data
                app_data["extracted_data"] = self._format_extracted_data(extracted_fields)
                app_data["required_fields"] = self._format_required_fields(required_fields)
                app_data["uploaded_documents"] = self._format_documents(documents)
                
                return app_data
            else:
                return None
                
        except Exception as e:
            print(f"Error getting application: {e}")
            return None
    
    def add_document(self, application_id: str, document_data: Dict) -> Dict:
        """Add document to Supabase"""
        try:
            # Prepare document data
            doc_data = {
                "document_id": document_data["document_id"],
                "application_id": application_id,
                "filename": document_data["filename"],
                "document_type": document_data["document_type"],
                "confidence": document_data["confidence"],
                "uploaded_at": document_data["uploaded_at"],
                "textract_response": document_data.get("textract_response", "")
            }
            
            # Insert document
            result = self.client.table("documents").insert(doc_data).execute()
            
            if result.data:
                # Add extracted fields as separate rows
                for field in document_data["extracted_fields"]:
                    self._add_extracted_field(
                        application_id=application_id,
                        document_id=document_data["document_id"],
                        field_name=field["field_name"],
                        field_value=field["value"],
                        confidence=field["confidence"],
                        source_document=document_data["document_type"]
                    )
                
                return result.data[0]
            else:
                raise Exception("Failed to add document")
                
        except Exception as e:
            print(f"Error adding document: {e}")
            raise
    
    def _add_extracted_field(self, application_id: str, document_id: str, field_name: str, 
                           field_value: str, confidence: float, source_document: str):
        """Add a single extracted field to the database"""
        try:
            field_data = {
                "application_id": application_id,
                "document_id": document_id,
                "field_name": field_name,
                "field_value": field_value,
                "confidence": confidence,
                "source_document": source_document,
                "extracted_at": datetime.now().isoformat()
            }
            
            self.client.table("extracted_fields").insert(field_data).execute()
            
        except Exception as e:
            print(f"Error adding extracted field: {e}")
            raise
    
    def get_extracted_fields(self, application_id: str) -> List[Dict]:
        """Get all extracted fields for an application"""
        try:
            result = self.client.table("extracted_fields").select("*").eq("application_id", application_id).execute()
            return result.data or []
            
        except Exception as e:
            print(f"Error getting extracted fields: {e}")
            return []
    
    def get_required_fields(self, application_id: str) -> List[Dict]:
        """Get all required fields for an application"""
        try:
            result = self.client.table("required_fields").select("*").eq("application_id", application_id).execute()
            return result.data or []
            
        except Exception as e:
            print(f"Error getting required fields: {e}")
            return []
    
    def get_documents(self, application_id: str) -> List[Dict]:
        """Get all documents for an application"""
        try:
            result = self.client.table("documents").select("*").eq("application_id", application_id).execute()
            return result.data or []
            
        except Exception as e:
            print(f"Error getting documents: {e}")
            return []
    
    def get_missing_fields(self, application_id: str) -> List[Dict]:
        """Get missing required fields for an application"""
        try:
            result = self.client.table("required_fields").select("*").eq("application_id", application_id).eq("status", "missing").execute()
            return result.data or []
            
        except Exception as e:
            print(f"Error getting missing fields: {e}")
            return []
    
    def get_missing_documents(self, application_id: str) -> List[str]:
        """Get missing document types for an application - only return document types where required fields are still missing"""
        try:
            # Get all required fields and their source documents
            required_fields = self.get_required_fields(application_id)
            
            # Get uploaded document types
            documents = self.get_documents(application_id)
            uploaded_types = [doc["document_type"] for doc in documents]
            
            # For each document type, check if any of its required fields are still missing
            document_types_needed = set()
            
            for field in required_fields:
                if field.get("status") == "missing" and field.get("source_documents"):
                    # This field is missing, so we need at least one of its source documents
                    document_types_needed.update(field["source_documents"])
            
            # Only return document types that haven't been uploaded AND are still needed
            missing_types = list(document_types_needed - set(uploaded_types))
            return missing_types
            
        except Exception as e:
            print(f"Error getting missing documents: {e}")
            return []
    
    def calculate_completion_percentage(self, application_id: str) -> float:
        """Calculate application completion percentage"""
        try:
            # Call the database function to calculate completion percentage
            result = self.client.rpc('calculate_completion_percentage', {'app_id': application_id}).execute()
            return result.data or 0.0
            
        except Exception as e:
            print(f"Error calculating completion percentage: {e}")
            return 0.0
    
    def _format_extracted_data(self, extracted_fields: List[Dict]) -> Dict:
        """Format extracted fields into the expected structure"""
        formatted_data = {}
        for field in extracted_fields:
            formatted_data[field["field_name"]] = {
                "value": field["field_value"],
                "source_document": field["source_document"],
                "confidence": field["confidence"]
            }
        return formatted_data
    
    def _format_required_fields(self, required_fields: List[Dict]) -> Dict:
        """Format required fields into the expected structure"""
        formatted_fields = {}
        for field in required_fields:
            formatted_fields[field["field_name"]] = {
                "status": field["status"],
                "source_documents": field.get("source_documents", [])
            }
        return formatted_fields
    
    def _format_documents(self, documents: List[Dict]) -> List[Dict]:
        """Format documents into the expected structure"""
        formatted_docs = []
        for doc in documents:
            formatted_docs.append({
                "document_type": doc["document_type"],
                "filename": doc["filename"],
                "uploaded_at": doc["uploaded_at"]
            })
        return formatted_docs
    
    def search_applications_by_field(self, field_name: str, field_value: str) -> List[Dict]:
        """Search applications by extracted field value"""
        try:
            result = self.client.table("extracted_fields").select("application_id").eq("field_name", field_name).ilike("field_value", f"%{field_value}%").execute()
            
            application_ids = [row["application_id"] for row in result.data]
            applications = []
            
            for app_id in application_ids:
                app = self.get_application(app_id)
                if app:
                    applications.append(app)
            
            return applications
            
        except Exception as e:
            print(f"Error searching applications: {e}")
            return []
    
    def get_field_validation_data(self, application_id: str) -> Dict:
        """Get data for field validation"""
        try:
            extracted_fields = self.get_extracted_fields(application_id)
            required_fields = self.get_required_fields(application_id)
            
            validation_data = {
                "extracted_fields": extracted_fields,
                "required_fields": required_fields,
                "missing_fields": self.get_missing_fields(application_id),
                "completion_percentage": self.calculate_completion_percentage(application_id)
            }
            
            return validation_data
            
        except Exception as e:
            print(f"Error getting validation data: {e}")
            return {}
