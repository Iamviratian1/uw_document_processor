import boto3
import pymongo
import os
import requests

# MongoDB setup
mongo_uri = os.getenv('MONGO_URI', 'mongodb://mongodb:27017/')
client = pymongo.MongoClient(mongo_uri)
db = client['invoice_db']
collection = db['invoices']

# AWS Textract client setup
textract = boto3.client('textract', region_name='us-west-2')

# Llama model server URL
llama_api_url = os.getenv('LLAMA_API_URL', 'http://localhost:8000/v1/prompt')

# List of required fields
REQUIRED_FIELDS = ["Invoice number", "Date", "Vendor name", "Total amount"]

# Function to interact with Ollama Llama 3 (sending prompts)
def extract_with_llm(prompt_text):
    response = requests.post(
        llama_api_url,
        json={"prompt": prompt_text}
    )
    response_data = response.json()
    return response_data.get('text', '')

# Function to analyze document with AWS Textract
def analyze_document_with_textract(document_path):
    with open(document_path, 'rb') as document:
        response = textract.analyze_document(
            Document={'Bytes': document.read()},
            FeatureTypes=['FORMS', 'TABLES']
        )
    return response

# Parse AWS Textract response and generate raw text output
def parse_textract_response(response):
    extracted_data = {}
    raw_text = ""

    # Parse key-value pairs
    for block in response['Blocks']:
        if block['BlockType'] == 'KEY_VALUE_SET':
            key, value = None, None
            for relationship in block.get('Relationships', []):
                if relationship['Type'] == 'CHILD':
                    for child_id in relationship['Ids']:
                        child_block = next(b for b in response['Blocks'] if b['Id'] == child_id)
                        if block['EntityTypes'][0] == 'KEY':
                            key = child_block['Text']
                        elif block['EntityTypes'][0] == 'VALUE':
                            value = child_block['Text']
            if key and value:
                extracted_data[key] = value
                raw_text += f"{key}: {value}\n"

    # Parse tables
    for block in response['Blocks']:
        if block['BlockType'] == 'TABLE':
            table = []
            for relationship in block.get('Relationships', []):
                if relationship['Type'] == 'CHILD':
                    for child_id in relationship['Ids']:
                        child_block = next(b for b in response['Blocks'] if b['Id'] == child_id)
                        if child_block['BlockType'] == 'CELL':
                            table.append(child_block['Text'])
            extracted_data['table'] = table
            raw_text += "Table: " + str(table) + "\n"
    
    return extracted_data, raw_text

# Function to validate if all required fields are extracted
def validate_extracted_data(extracted_data):
    for field in REQUIRED_FIELDS:
        if field not in extracted_data or not extracted_data[field]:
            return False
    return True

# Vendor-specific LLM-based prompt for extraction
def process_with_llm(raw_text, vendor):
    # Define vendor-specific prompt
    prompt = f"""
    You are analyzing an invoice from {vendor}. Extract the following fields:
    - Invoice number
    - Date
    - Vendor name and address
    - Line items with quantity, description, and price
    - Total amount

    Text:
    {raw_text}
    """
    
    llm_response = extract_with_llm(prompt)
    return llm_response

# Store processed data in MongoDB
def store_in_mongo(data):
    collection.insert_one(data)

def process_invoice(document_path, vendor):
    # Step 1: Analyze document with AWS Textract
    textract_response = analyze_document_with_textract(document_path)
    
    # Step 2: Parse the response to get extracted data
    extracted_data, raw_text = parse_textract_response(textract_response)
    
    # Step 3: Validate if all required data is extracted
    if validate_extracted_data(extracted_data):
        # All necessary data is extracted, store directly in MongoDB
        store_in_mongo({
            "vendor": vendor,
            "extracted_data": extracted_data,
            "source": "Textract"
        })
    else:
        # If necessary data is missing, use LLM to process the raw text
        llm_extracted_data = process_with_llm(raw_text, vendor)
        
        # Store the processed LLM-based extraction in MongoDB
        store_in_mongo({
            "vendor": vendor,
            "llm_extracted_data": llm_extracted_data,
            "textract_raw_data": extracted_data,
            "source": "LLM"
        })

# Example execution
if __name__ == "__main__":
    invoices_path = "./invoices/"
    vendor_name = "VendorA"  # Specify vendor name here
    for filename in os.listdir(invoices_path):
        if filename.endswith(".pdf"):
            process_invoice(os.path.join(invoices_path, filename), vendor_name)
