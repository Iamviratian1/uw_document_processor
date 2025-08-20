import os
import json
from typing import Dict, List, Optional, Any
from supabase import create_client, Client
from datetime import datetime

class SupabaseSimplifiedManager:
    def __init__(self):
        self.supabase_url = os.getenv('SUPABASE_URL')
        self.supabase_key = os.getenv('SUPABASE_KEY')
        
        if not self.supabase_url or not self.supabase_key:
            raise ValueError("❌ Missing environment variables: SUPABASE_URL, SUPABASE_KEY")
        
        try:
            self.client: Client = create_client(self.supabase_url, self.supabase_key)
            print("✅ Supabase connection established")
        except Exception as e:
            raise Exception(f"❌ Supabase connection failed: {e}")

    def create_application(self, application_id: str) -> bool:
        """Create a new application with default nested structure"""
        try:
            # The default structure is already defined in the schema
            result = self.client.table('applications').insert({
                'application_id': application_id
            }).execute()
            
            print(f"✅ Application created: {application_id}")
            return True
        except Exception as e:
            print(f"❌ Error creating application: {e}")
            return False

    def get_application(self, application_id: str) -> Optional[Dict]:
        """Get application data with nested fields"""
        try:
            result = self.client.table('applications').select('*').eq('application_id', application_id).execute()
            
            if result.data:
                app_data = result.data[0]
                # Convert JSONB to Python dict for easier handling
                app_data['required_fields'] = app_data.get('required_fields', {})
                app_data['extracted_fields'] = app_data.get('extracted_fields', [])
                app_data['uploaded_documents'] = app_data.get('uploaded_documents', [])
                return app_data
            return None
        except Exception as e:
            print(f"❌ Error getting application: {e}")
            return None

    def add_document(self, application_id: str, document_info: Dict) -> bool:
        """Add a document and update the application's nested fields"""
        try:
            # Insert document
            doc_result = self.client.table('documents').insert({
                'application_id': application_id,
                'document_id': document_info['document_id'],
                'filename': document_info['filename'],
                'document_type': document_info['document_type'],
                'confidence': document_info['confidence'],
                'textract_response': document_info.get('textract_response', ''),
                'extracted_fields': document_info['extracted_fields']
            }).execute()
            
            # Get current application data
            current_app = self.client.table('applications').select('extracted_fields, uploaded_documents, required_fields').eq('application_id', application_id).execute()
            
            if current_app.data:
                current_data = current_app.data[0]
                current_extracted = current_data.get('extracted_fields', [])
                current_uploaded = current_data.get('uploaded_documents', [])
                current_required_fields = current_data.get('required_fields', {})
                
                # Append new data
                new_extracted = current_extracted + document_info['extracted_fields']
                new_uploaded = current_uploaded + [{
                    'document_type': document_info['document_type'],
                    'filename': document_info['filename'],
                    'uploaded_at': document_info['uploaded_at']
                }]
                
                # Update required_fields status based on extracted fields
                updated_required_fields = current_required_fields.copy()
                
                # Field name mapping from extracted to schema
                field_mapping = {
                    'EMPLOYEE_NAME': 'employee_name',
                    'EMPLOYER_NAME': 'employer_name',
                    'GROSS_PAY': 'gross_pay',
                    'NET_PAY': 'net_pay',
                    'ACCOUNT_HOLDER_NAME': 'account_holder_name',
                    'ACCOUNT_NUMBER': 'account_number',
                    'BANK_NAME': 'bank_name',
                    'STATEMENT_PERIOD': 'statement_period',
                    'OPENING_BALANCE': 'opening_balance',
                    'CLOSING_BALANCE': 'closing_balance',
                    'STATEMENT_DATE': 'statement_date',
                    'FULL_NAME': 'full_legal_name',
                    'DATE_OF_BIRTH': 'date_of_birth',
                    'ADDRESS': 'current_address'
                }
                
                for extracted_field in document_info['extracted_fields']:
                    extracted_field_name = extracted_field.get('field_name')
                    # Map the field name to schema format
                    field_name = field_mapping.get(extracted_field_name, extracted_field_name.lower())
                    
                    if field_name in updated_required_fields:
                        updated_required_fields[field_name]['status'] = 'completed'
                        updated_required_fields[field_name]['value'] = extracted_field.get('value')
                        print(f"✅ Updated field {field_name} to completed with value: {extracted_field.get('value')}")
                    else:
                        print(f"⚠️ Field {field_name} not found in required_fields schema")
                
                # Update application
            try:
                self.client.table('applications').update({
                    'extracted_fields': new_extracted,
                    'uploaded_documents': new_uploaded,
                    'required_fields': updated_required_fields
                }).eq('application_id', application_id).execute()
            except Exception as e:
                print(f"⚠️ Warning: Could not update application in Supabase: {e}")
                print("⚠️ This usually means the simplified schema hasn't been applied yet.")
                print("⚠️ Data will be stored in documents table only.")
                # Continue without updating the application table
            
            print(f"✅ Document added: {document_info['filename']}")
            return True
        except Exception as e:
            print(f"❌ Error adding document: {e}")
            return False

    def get_required_fields(self, application_id: str) -> List[Dict]:
        """Get all required fields with their status from nested structure"""
        try:
            result = self.client.table('applications').select('required_fields').eq('application_id', application_id).execute()
            
            if result.data:
                required_fields = result.data[0]['required_fields']
                # Convert nested JSONB to list format for frontend compatibility
                fields_list = []
                for field_name, field_data in required_fields.items():
                    fields_list.append({
                        'field_name': field_name,
                        'status': field_data.get('status', 'missing'),
                        'value': field_data.get('value'),
                        'source_documents': field_data.get('source_documents', [])
                    })
                return fields_list
            return []
        except Exception as e:
            print(f"❌ Error getting required fields: {e}")
            return []

    def get_extracted_fields(self, application_id: str) -> List[Dict]:
        """Get all extracted fields from nested structure"""
        try:
            result = self.client.table('applications').select('extracted_fields').eq('application_id', application_id).execute()
            
            if result.data:
                return result.data[0]['extracted_fields']
            return []
        except Exception as e:
            print(f"⚠️ Warning: Could not get extracted fields from applications table: {e}")
            print("⚠️ Falling back to documents table...")
            # Fallback: get extracted fields from documents table
            try:
                result = self.client.table('documents').select('extracted_fields').eq('application_id', application_id).execute()
                all_fields = []
                for doc in result.data:
                    if doc.get('extracted_fields'):
                        all_fields.extend(doc['extracted_fields'])
                return all_fields
            except Exception as e2:
                print(f"❌ Error getting extracted fields from documents table: {e2}")
                return []

    def get_documents(self, application_id: str) -> List[Dict]:
        """Get all uploaded documents"""
        try:
            result = self.client.table('documents').select('*').eq('application_id', application_id).execute()
            return result.data
        except Exception as e:
            print(f"❌ Error getting documents: {e}")
            return []

    def get_missing_fields(self, application_id: str) -> List[Dict]:
        """Get only missing fields from nested structure"""
        try:
            required_fields = self.get_required_fields(application_id)
            return [field for field in required_fields if field['status'] == 'missing']
        except Exception as e:
            print(f"❌ Error getting missing fields: {e}")
            return []

    def get_missing_documents(self, application_id: str) -> List[Dict]:
        """Get missing document types grouped by missing fields"""
        try:
            # Get uploaded document types
            result = self.client.table('documents').select('document_type').eq('application_id', application_id).execute()
            uploaded_types = [doc['document_type'] for doc in result.data] if result.data else []
            print(f"🔍 Uploaded document types: {uploaded_types}")
            
            # Get required fields to see what documents are needed
            required_fields = self.get_required_fields(application_id)
            print(f"🔍 Required fields: {len(required_fields)}")
            
            # Group missing documents by the fields they can satisfy
            missing_docs_by_field = {}
            
            for field in required_fields:
                if field['status'] == 'missing':
                    field_name = field['field_name']
                    source_docs = field.get('source_documents', [])
                    print(f"🔍 Field '{field_name}' is missing, source docs: {source_docs}")
                    
                    # Find which documents for this field haven't been uploaded
                    missing_for_field = []
                    for doc_type in source_docs:
                        if doc_type not in uploaded_types:
                            missing_for_field.append(doc_type)
                    
                    if missing_for_field:
                        missing_docs_by_field[field_name] = {
                            'field_name': field_name,
                            'missing_documents': missing_for_field,
                            'field_display_name': field_name.replace('_', ' ').title()
                        }
                        print(f"✅ Field '{field_name}' needs documents: {missing_for_field}")
            
            print(f"🔍 Final missing documents by field: {missing_docs_by_field}")
            return list(missing_docs_by_field.values())
        except Exception as e:
            print(f"❌ Error getting missing documents: {e}")
            return []

    def calculate_completion_percentage(self, application_id: str) -> float:
        """Calculate completion percentage manually"""
        try:
            required_fields = self.get_required_fields(application_id)
            if not required_fields:
                return 0.0
            
            completed_count = sum(1 for field in required_fields if field['status'] == 'completed')
            total_count = len(required_fields)
            
            percentage = (completed_count / total_count) * 100 if total_count > 0 else 0.0
            
            # Update the completion percentage in the database
            try:
                self.client.table('applications').update({
                    'completion_percentage': percentage
                }).eq('application_id', application_id).execute()
            except Exception as e:
                print(f"⚠️ Warning: Could not update completion percentage: {e}")
            
            return percentage
        except Exception as e:
            print(f"❌ Error calculating completion percentage: {e}")
            return 0.0

    def update_field_status(self, application_id: str, field_name: str, status: str, value: str = None) -> bool:
        """Update a specific field's status and value in the nested structure - simplified version"""
        try:
            # Get current required_fields
            result = self.client.table('applications').select('required_fields').eq('application_id', application_id).execute()
            if not result.data:
                return False
            
            required_fields = result.data[0]['required_fields']
            
            # Update the specific field
            if field_name in required_fields:
                required_fields[field_name]['status'] = status
                if value is not None:
                    required_fields[field_name]['value'] = value
            
            # Update the database
            self.client.table('applications').update({
                'required_fields': required_fields
            }).eq('application_id', application_id).execute()
            
            # Recalculate completion percentage
            self.calculate_completion_percentage(application_id)
            
            return True
        except Exception as e:
            print(f"❌ Error updating field status: {e}")
            return False

    def get_application_summary(self, application_id: str) -> Dict[str, Any]:
        """Get a complete summary of the application"""
        try:
            app_data = self.get_application(application_id)
            if not app_data:
                return {}
            
            return {
                'application_id': application_id,
                'status': app_data.get('status', 'document_upload'),
                'created_at': app_data.get('created_at'),
                'completion_percentage': app_data.get('completion_percentage', 0.0),
                'required_fields': self.get_required_fields(application_id),
                'extracted_fields': self.get_extracted_fields(application_id),
                'uploaded_documents': app_data.get('uploaded_documents', []),
                'missing_documents': self.get_missing_documents(application_id)
            }
        except Exception as e:
            print(f"❌ Error getting application summary: {e}")
            return {}
