# document_processor.py
import time
import asyncio
import json
import trp.trp2 as t2
from config.aws_clients import textract_client, sqs_client
from config.settings import SNS_TOPIC_ARN, SQS_QUEUE_URL
from aiobotocore.session import get_session

class DocumentProcessor:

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
        await self.initialize_clients()

        # job_found = False
        start_time = time.time()
        response = await self.textract.start_document_analysis(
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
        results = await self.get_results(start_time, response["JobId"])

        await self.close_clients()
        print(f'sessions of clients closed after requests: {response["JobId"]}')
        return results

    async def get_results(self, start_time, job_id):
        """
        Parse Results From Textract
        """
        while True:
            response = await self.textract.get_document_analysis(JobId=job_id)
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
                    response = await self.textract.get_document_analysis(JobId=job_id, MaxResults=max_results)
                # page > 1
                else:
                    response = await self.textract.get_document_analysis(JobId=job_id, MaxResults=max_results, NextToken=pagination_token)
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

