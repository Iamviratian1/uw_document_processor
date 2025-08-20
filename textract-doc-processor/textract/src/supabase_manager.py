import os
import json
from typing import Dict, List, Any, Optional
from datetime import datetime
from supabase import create_client, Client
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

class SupabaseManager:
    def __init__(self):
        self.supabase_url = os.getenv("SUPABASE_URL")
        self.supabase_key = os.getenv("SUPABASE_KEY")
        
        if not self.supabase_url or not self.supabase_key:
            raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in .env file")
        
        self.client: Client = create_client(self.supabase_url, self.supabase_key)
        
        # Initialize tables if they don't exist
        self._init_tables()
    
    def _init_tables(self):
        """Initialize database tables if they don't exist"""
        try:
            # Create applications table
            self.client.table("applications").select("id").limit(1).execute()
        except Exception:
            print("Note: 'applications' table may not exist. Create it in Supabase dashboard.")
        
        try:
            # Create documents table
            self.client.table("documents").select("id").limit(1).execute()
        except Exception:
            print("Note: 'documents' table may not exist. Create it in Supabase dashboard.")
    
    def create_application(self, application_id: str, application_data: Dict) -> Dict:
        """Create a new application in Supabase"""
        try:
            # Prepare data for Supabase
            supabase_data = {
                "application_id": application_id,
                "created_at": application_data["created_at"],
                "status": application_data["status"],
                "required_fields": json.dumps(application_data["required_fields"]),
                "extracted_data": json.dumps(application_data["extracted_data"]),
                "uploaded_documents": json.dumps(application_data["uploaded_documents"])
            }
            
            result = self.client.table("applications").insert(supabase_data).execute()
            
            if result.data:
                return result.data[0]
            else:
                raise Exception("Failed to create application")
                
        except Exception as e:
            print(f"Error creating application: {e}")
            raise
    
    def get_application(self, application_id: str) -> Optional[Dict]:
        """Get application by ID from Supabase"""
        try:
            result = self.client.table("applications").select("*").eq("application_id", application_id).execute()
            
            if result.data:
                app_data = result.data[0]
                # Parse JSON fields back to dictionaries
                app_data["required_fields"] = json.loads(app_data["required_fields"])
                app_data["extracted_data"] = json.loads(app_data["extracted_data"])
                app_data["uploaded_documents"] = json.loads(app_data["uploaded_documents"])
                return app_data
            else:
                return None
                
        except Exception as e:
            print(f"Error getting application: {e}")
            return None
    
    def update_application(self, application_id: str, application_data: Dict) -> Dict:
        """Update application data in Supabase"""
        try:
            # Prepare data for Supabase
            supabase_data = {
                "status": application_data["status"],
                "required_fields": json.dumps(application_data["required_fields"]),
                "extracted_data": json.dumps(application_data["extracted_data"]),
                "uploaded_documents": json.dumps(application_data["uploaded_documents"]),
                "updated_at": datetime.now().isoformat()
            }
            
            result = self.client.table("applications").update(supabase_data).eq("application_id", application_id).execute()
            
            if result.data:
                return result.data[0]
            else:
                raise Exception("Failed to update application")
                
        except Exception as e:
            print(f"Error updating application: {e}")
            raise
    
    def add_document(self, application_id: str, document_data: Dict) -> Dict:
        """Add document to Supabase"""
        try:
            # Prepare data for Supabase
            supabase_data = {
                "document_id": document_data["document_id"],
                "application_id": application_id,
                "filename": document_data["filename"],
                "document_type": document_data["document_type"],
                "confidence": document_data["confidence"],
                "uploaded_at": document_data["uploaded_at"],
                "extracted_fields": json.dumps(document_data["extracted_fields"])
            }
            
            result = self.client.table("documents").insert(supabase_data).execute()
            
            if result.data:
                return result.data[0]
            else:
                raise Exception("Failed to add document")
                
        except Exception as e:
            print(f"Error adding document: {e}")
            raise
    
    def get_documents(self, application_id: str) -> List[Dict]:
        """Get all documents for an application from Supabase"""
        try:
            result = self.client.table("documents").select("*").eq("application_id", application_id).execute()
            
            documents = []
            for doc in result.data:
                doc["extracted_fields"] = json.loads(doc["extracted_fields"])
                documents.append(doc)
            
            return documents
            
        except Exception as e:
            print(f"Error getting documents: {e}")
            return []
    
    def get_all_applications(self) -> List[Dict]:
        """Get all applications from Supabase"""
        try:
            result = self.client.table("applications").select("*").execute()
            
            applications = []
            for app in result.data:
                app["required_fields"] = json.loads(app["required_fields"])
                app["extracted_data"] = json.loads(app["extracted_data"])
                app["uploaded_documents"] = json.loads(app["uploaded_documents"])
                applications.append(app)
            
            return applications
            
        except Exception as e:
            print(f"Error getting all applications: {e}")
            return []
    
    def delete_application(self, application_id: str) -> bool:
        """Delete application and its documents from Supabase"""
        try:
            # Delete documents first
            self.client.table("documents").delete().eq("application_id", application_id).execute()
            
            # Delete application
            result = self.client.table("applications").delete().eq("application_id", application_id).execute()
            
            return len(result.data) > 0
            
        except Exception as e:
            print(f"Error deleting application: {e}")
            return False
    
    def search_applications(self, search_term: str) -> List[Dict]:
        """Search applications by extracted data"""
        try:
            # Search in extracted_data JSON field
            result = self.client.table("applications").select("*").textSearch("extracted_data", search_term).execute()
            
            applications = []
            for app in result.data:
                app["required_fields"] = json.loads(app["required_fields"])
                app["extracted_data"] = json.loads(app["extracted_data"])
                app["uploaded_documents"] = json.loads(app["uploaded_documents"])
                applications.append(app)
            
            return applications
            
        except Exception as e:
            print(f"Error searching applications: {e}")
            return []
