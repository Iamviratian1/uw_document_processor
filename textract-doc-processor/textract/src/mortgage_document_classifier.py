import requests
import json
import time
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum

class DocumentType(Enum):
    PASSPORT = "passport"
    DRIVERS_LICENSE = "drivers_license"
    PR_CARD = "pr_card"
    BIRTH_CERTIFICATE = "birth_certificate"
    CITIZENSHIP_CARD = "citizenship_card"
    UTILITY_BILL = "utility_bill"
    LEASE_AGREEMENT = "lease_agreement"
    GOVERNMENT_CORRESPONDENCE = "government_correspondence"
    MARRIAGE_CERTIFICATE = "marriage_certificate"
    DIVORCE_DECREE = "divorce_decree"
    SEPARATION_AGREEMENT = "separation_agreement"
    CITIZENSHIP_CERTIFICATE = "citizenship_certificate"
    WORK_PERMIT = "work_permit"
    STUDY_PERMIT = "study_permit"
    EARNINGS_STATEMENT = "earnings_statement"
    PAY_STUB = "pay_stub"
    BANK_STATEMENT = "bank_statement"
    UNKNOWN = "unknown"

@dataclass
class ExtractedField:
    field_name: str
    value: str
    confidence: float
    source_document: str

@dataclass
class DocumentClassification:
    document_type: DocumentType
    confidence: float
    extracted_fields: List[ExtractedField]
    raw_textract_response: str

class MortgageDocumentClassifier:
    def __init__(self, api_base_url: str = "http://localhost:3000"):
        self.api_base_url = api_base_url
        
        # Document type mapping based on Textract responses
        self.document_type_mapping = {
            "passport": DocumentType.PASSPORT,
            "driver": DocumentType.DRIVERS_LICENSE,
            "license": DocumentType.DRIVERS_LICENSE,
            "permanent resident": DocumentType.PR_CARD,
            "pr card": DocumentType.PR_CARD,
            "birth certificate": DocumentType.BIRTH_CERTIFICATE,
            "citizenship card": DocumentType.CITIZENSHIP_CARD,
            "utility": DocumentType.UTILITY_BILL,
            "electric": DocumentType.UTILITY_BILL,
            "gas": DocumentType.UTILITY_BILL,
            "water": DocumentType.UTILITY_BILL,
            "lease": DocumentType.LEASE_AGREEMENT,
            "rental": DocumentType.LEASE_AGREEMENT,
            "government": DocumentType.GOVERNMENT_CORRESPONDENCE,
            "marriage": DocumentType.MARRIAGE_CERTIFICATE,
            "divorce": DocumentType.DIVORCE_DECREE,
            "separation": DocumentType.SEPARATION_AGREEMENT,
            "citizenship certificate": DocumentType.CITIZENSHIP_CERTIFICATE,
            "work permit": DocumentType.WORK_PERMIT,
            "study permit": DocumentType.STUDY_PERMIT,
            "earnings": DocumentType.EARNINGS_STATEMENT,  # For earnings statements
            "earnings statement": DocumentType.EARNINGS_STATEMENT,  # For earnings statements
            "pay": DocumentType.PAY_STUB,  # For pay stubs
            "pay stub": DocumentType.PAY_STUB,  # For pay stubs
            "stub": DocumentType.PAY_STUB,   # For pay stubs
            "bank": DocumentType.BANK_STATEMENT,  # For bank statements
            "account statement": DocumentType.BANK_STATEMENT,  # For bank statements
            "bank statement": DocumentType.BANK_STATEMENT,  # For bank statements
            "cibc": DocumentType.BANK_STATEMENT,  # For CIBC bank statements
            "statement": DocumentType.BANK_STATEMENT  # For general statements (bank statements)
        }
        
        # Field extraction queries for each document type
        self.field_queries = {
            DocumentType.PASSPORT: [
                {"Text": "What is the passport number?", "Alias": "PASSPORT_NUMBER"},
                {"Text": "What is the holder's full name?", "Alias": "FULL_NAME"},
                {"Text": "What is the date of birth?", "Alias": "DATE_OF_BIRTH"},
                {"Text": "What is the nationality?", "Alias": "NATIONALITY"},
                {"Text": "What is the expiry date?", "Alias": "EXPIRY_DATE"}
            ],
            DocumentType.DRIVERS_LICENSE: [
                {"Text": "What is the license number?", "Alias": "LICENSE_NUMBER"},
                {"Text": "What is the holder's full name?", "Alias": "FULL_NAME"},
                {"Text": "What is the date of birth?", "Alias": "DATE_OF_BIRTH"},
                {"Text": "What is the address?", "Alias": "ADDRESS"},
                {"Text": "What is the expiry date?", "Alias": "EXPIRY_DATE"}
            ],
            DocumentType.PR_CARD: [
                {"Text": "What is the card number?", "Alias": "CARD_NUMBER"},
                {"Text": "What is the holder's full name?", "Alias": "FULL_NAME"},
                {"Text": "What is the date of birth?", "Alias": "DATE_OF_BIRTH"},
                {"Text": "What is the expiry date?", "Alias": "EXPIRY_DATE"}
            ],
            DocumentType.UTILITY_BILL: [
                {"Text": "What is the service address?", "Alias": "ADDRESS"},
                {"Text": "What is the account number?", "Alias": "ACCOUNT_NUMBER"},
                {"Text": "What is the service provider name?", "Alias": "PROVIDER_NAME"},
                {"Text": "What is the bill date?", "Alias": "BILL_DATE"}
            ],
            DocumentType.LEASE_AGREEMENT: [
                {"Text": "What is the property address?", "Alias": "PROPERTY_ADDRESS"},
                {"Text": "What is the tenant's name?", "Alias": "TENANT_NAME"},
                {"Text": "What is the lease start date?", "Alias": "LEASE_START_DATE"},
                {"Text": "What is the lease end date?", "Alias": "LEASE_END_DATE"}
            ],
            DocumentType.MARRIAGE_CERTIFICATE: [
                {"Text": "What is the spouse's name?", "Alias": "SPOUSE_NAME"},
                {"Text": "What is the marriage date?", "Alias": "MARRIAGE_DATE"},
                {"Text": "What is the place of marriage?", "Alias": "MARRIAGE_PLACE"}
            ],
                            DocumentType.EARNINGS_STATEMENT: [
                    {"Text": "What is the employee's name?", "Alias": "EMPLOYEE_NAME"},
                    {"Text": "What is the employer name?", "Alias": "EMPLOYER_NAME"},
                    {"Text": "What is the gross pay amount?", "Alias": "GROSS_PAY"},
                    {"Text": "What is the net pay amount?", "Alias": "NET_PAY"}
                ],
                            DocumentType.PAY_STUB: [
                    {"Text": "What is the employee's name?", "Alias": "EMPLOYEE_NAME"},
                    {"Text": "What is the employer name?", "Alias": "EMPLOYER_NAME"},
                    {"Text": "What is the gross pay amount?", "Alias": "GROSS_PAY"},
                    {"Text": "What is the net pay amount?", "Alias": "NET_PAY"}
                ],
            DocumentType.BANK_STATEMENT: [
                {"Text": "What is the account holder's name?", "Alias": "ACCOUNT_HOLDER_NAME"},
                {"Text": "What is the account number?", "Alias": "ACCOUNT_NUMBER"},
                {"Text": "What is the bank name?", "Alias": "BANK_NAME"},
                {"Text": "What is the statement period?", "Alias": "STATEMENT_PERIOD"},
                {"Text": "What is the opening balance?", "Alias": "OPENING_BALANCE"},
                {"Text": "What is the closing balance?", "Alias": "CLOSING_BALANCE"},
                {"Text": "What is the statement date?", "Alias": "STATEMENT_DATE"}
            ]
        }

    def classify_document(self, file_path: str) -> DocumentClassification:
        """
        Classify a document and extract relevant fields
        """
        try:
            # Step 1: Classify the document type
            classification_response = self._ask_document_type(file_path)
            
            # Step 2: Map to document type for field extraction
            document_type = self._map_response_to_document_type(classification_response)
            
            # Step 3: Extract fields based on document type
            extracted_fields = []
            if document_type in self.field_queries:
                print(f"DEBUG: Document type {document_type.value} has field queries, extracting fields...")
                extracted_fields = self._extract_fields(file_path, document_type)
                print(f"DEBUG: Extracted {len(extracted_fields)} fields")
            else:
                print(f"DEBUG: Document type {document_type.value} has no field queries")
            
            return DocumentClassification(
                document_type=document_type,
                confidence=0.9,
                extracted_fields=extracted_fields,
                raw_textract_response=classification_response
            )
            
        except Exception as e:
            print(f"Error classifying document: {e}")
            return DocumentClassification(
                document_type=DocumentType.UNKNOWN,
                confidence=0.0,
                extracted_fields=[],
                raw_textract_response=""
            )

    def _ask_document_type(self, file_path: str) -> str:
        """
        Ask Textract what type of document this is
        """
        url = f"{self.api_base_url}/v1/aws/qna/conversations"
        
        with open(file_path, 'rb') as file:
            files = {'file': file}
            data = {'query': 'What is this document?'}
            
            response = requests.post(url, files=files, data=data)
            
            if response.status_code == 200:
                result = response.json()
                textract_response = result.get('result', {}).get('response', [{}])[0].get('text', '')
                print(f"DEBUG: Textract response: '{textract_response}'")
                return textract_response
            else:
                raise Exception(f"API call failed: {response.status_code}")

    def _map_response_to_document_type(self, response: str) -> DocumentType:
        """
        Map Textract response to document type
        """
        response_lower = response.lower()
        print(f"DEBUG: Mapping response: '{response_lower}'")
        
        for keyword, doc_type in self.document_type_mapping.items():
            if keyword in response_lower:
                print(f"DEBUG: Found match: '{keyword}' -> {doc_type.value}")
                return doc_type
        
        print(f"DEBUG: No match found, returning UNKNOWN")
        return DocumentType.UNKNOWN

    def _extract_fields(self, file_path: str, document_type: DocumentType) -> List[ExtractedField]:
        """
        Extract specific fields based on document type
        """
        queries = self.field_queries.get(document_type, [])
        print(f"DEBUG: Extracting fields for {document_type.value}, queries: {queries}")
        
        if not queries:
            print("DEBUG: No queries found for document type")
            return []
        
        url = f"{self.api_base_url}/v1/aws/qna"
        print(f"DEBUG: Calling field extraction API: {url}")
        
        with open(file_path, 'rb') as file:
            files = {'file': file}
            data = {'query': json.dumps({"Queries": queries})}
            
            print(f"DEBUG: Sending query data: {data}")
            response = requests.post(url, files=files, data=data)
            
            print(f"DEBUG: Field extraction response status: {response.status_code}")
            if response.status_code == 200:
                result = response.json()
                print(f"DEBUG: Field extraction result: {result}")
                extracted_fields = []
                
                for field_response in result.get('result', {}).get('response', []):
                    alias = field_response.get('alias', '')
                    text = field_response.get('text', '')
                    
                    print(f"DEBUG: Processing field - alias: '{alias}', text: '{text}'")
                    
                    if alias and text:
                        extracted_fields.append(ExtractedField(
                            field_name=alias,
                            value=text,
                            confidence=0.9,  # Placeholder confidence
                            source_document=document_type.value
                        ))
                
                print(f"DEBUG: Total extracted fields: {len(extracted_fields)}")
                return extracted_fields
            else:
                print(f"DEBUG: Field extraction failed with status {response.status_code}: {response.text}")
                return []

# Example usage
if __name__ == "__main__":
    classifier = MortgageDocumentClassifier()
    
    # Test with a document
    # result = classifier.classify_document("path/to/document.pdf")
    # print(f"Document Type: {result.document_type}")
    # print(f"Extracted Fields: {result.extracted_fields}")
