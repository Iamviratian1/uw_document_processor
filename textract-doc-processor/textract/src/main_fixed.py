import boto3
import pymongo
import json
import os
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# MongoDB setup
client = pymongo.MongoClient("mongodb://mongo:27017/")
db = client['invoice_db']
collection = db['invoices']

aws_access_key_id = os.getenv('AWS_ACCESS_KEY_ID')
aws_secret_access_key = os.getenv('AWS_SECRET_ACCESS_KEY')
aws_region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')

print('aws_access_key_id ======' + str(aws_access_key_id))
print('aws_secret_access_key ======' + str(aws_secret_access_key))

# AWS Textract client setup
textract = boto3.client('textract', 
                       aws_access_key_id=aws_access_key_id,
                       aws_secret_access_key=aws_secret_access_key, 
                       region_name=aws_region)

def analyze_document_with_textract(document_path):
    # Open the document
    with open(document_path, 'rb') as document:
        # Call AWS Textract
        response = textract.analyze_document(
            Document={'Bytes': document.read()},
            FeatureTypes=['FORMS', 'TABLES']
        )
        
    return response

def parse_textract_response(response):
    extracted_data = {}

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

    return extracted_data

def store_in_mongo(data):
    # Store the extracted data in MongoDB
    result = collection.insert_one(data)
    
    # Print the ID of the inserted document
    print(f"Document inserted with ID: {result.inserted_id}")

def retrieve_documents():
    # Retrieve all documents from the collection
    documents = collection.find()

    # Print the retrieved documents
    for document in documents:
        print(document)

    # Optional: Retrieve a single document with a specific condition
    query = {"name": "John Doe"}
    document = collection.find_one(query)

    if document:
        print("\nSingle document found:")
        print(document)
    else:
        print("\nNo document found with the specified query.")
    
def process_invoice(document_path):
    print("document_path =======" + document_path)
    # Step 1: Analyze document with AWS Textract
    textract_response = analyze_document_with_textract(document_path)
     
    # Step 2: Parse the response
    extracted_data = parse_textract_response(textract_response)
    
    # Step 3: Store in MongoDB
    print("Extracted data:")
    for key, value in extracted_data.items():
        print(f"  {key}: {value}")
    
    store_in_mongo(extracted_data)
    retrieve_documents()

if __name__ == "__main__":
    # Process the sample invoice
    sample_file = "sample_invoice.pdf"
    if os.path.exists(sample_file):
        process_invoice(sample_file)
    else:
        print(f"Sample file not found: {sample_file}")
        print("Processing all PDF files in current directory...")
        for filename in os.listdir("."):
            if filename.endswith(".pdf"):
                process_invoice(filename)
