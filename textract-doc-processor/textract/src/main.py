import boto3
import pymongo
import json

# MongoDB setup
client = pymongo.MongoClient("mongodb://mongo:27017/")
db = client['invoice_db']
collection = db['invoices']

import os

aws_access_key_id = os.getenv('AWS_ACCESS_KEY_ID')
aws_secret_access_key = os.getenv('AWS_SECRET_ACCESS_KEY')
aws_region = os.getenv('AWS_DEFAULT_REGION', 'us-east-1')  # Default to 'us-west-2' if not set

print ('aws_access_key_id ======'+aws_access_key_id)
print ('aws_secret_access_key ======'+aws_secret_access_key)

# AWS Textract client setup
textract = boto3.client('textract', aws_access_key_id=aws_access_key_id,
                         aws_secret_access_key=aws_secret_access_key, region_name='us-east-1')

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

    # # Parse tables
    # tables = []
    # for block in response['Blocks']:
    #     if block['BlockType'] == 'TABLE':
    #         table = []
    #         for relationship in block.get('Relationships', []):
    #             if relationship['Type'] == 'CHILD':
    #                 for child_id in relationship['Ids']:
    #                     child_block = next(b for b in response['Blocks'] if b['Id'] == child_id)
    #                     if child_block['BlockType'] == 'CELL':
    #                         table.append(child_block['Text'])
    #         tables.append(table)
    
    # extracted_data['tables'] = tables

    return extracted_data

def store_in_mongo(data):
    # Store the extracted data in MongoDB
    result = collection.insert_one(data)
    
    # Step 6: Print the ID of the inserted document
    print(f"Document inserted with ID: {result.inserted_id}")

def retrive_documents():
    # Step 4: Retrieve all documents from the collection
    documents = collection.find()

    # Step 5: Print the retrieved documents
    for document in documents:
        print(document)

    # Optional: Retrieve a single document with a specific condition (e.g., find by name)
    query = {"name": "John Doe"}
    document = collection.find_one(query)

    if document:
        print("\nSingle document found:")
        print(document)
    else:
        print("\nNo document found with the specified query.")
    
def process_invoice(document_path):
    print("document_path ======="+document_path)
    # Step 1: Analyze document with AWS Textract
    textract_response = analyze_document_with_textract(document_path)
     
    # Step 2: Parse the response
    extracted_data = parse_textract_response(textract_response)
    
    # Step 3: Store in MongoDB
    # print ("textract_response from aws ======"+extracted_data)
    # store_in_mongo(extracted_data)
    store_in_mongo(extracted_data)

    retrive_documents()

# # Example execution
# if __name__ == "__main__":
#     process_invoice("sample_invoice.pdf")
# # Example execution
# if __name__ == "__main__":
#     invoices_path = "./app/invoices/"
#     for filename in os.listdir(invoices_path):
#         if filename.endswith(".pdf"):
#             process_invoice(os.path.join(invoices_path, filename))

if __name__ == "__main__":
    invoices_path = "."
    for filename in os.listdir(invoices_path):
        if filename.endswith(".pdf"):
            process_invoice(os.path.join(invoices_path, filename))
