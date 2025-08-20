-- Simplified Supabase Schema with Nested Columns
-- This replaces the complex normalized structure with a simpler approach

-- Drop existing tables if they exist
DROP TABLE IF EXISTS extracted_fields CASCADE;
DROP TABLE IF EXISTS required_fields CASCADE;
DROP TABLE IF EXISTS documents CASCADE;
DROP TABLE IF EXISTS applications CASCADE;

-- Create applications table with nested fields structure
CREATE TABLE applications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id VARCHAR(255) UNIQUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    status VARCHAR(50) DEFAULT 'document_upload',
    
    -- Nested structure for required fields
    required_fields JSONB DEFAULT '{
        "full_legal_name": {"status": "missing", "value": null, "source_documents": ["passport", "drivers_license", "pr_card"]},
        "date_of_birth": {"status": "missing", "value": null, "source_documents": ["passport", "drivers_license", "pr_card", "birth_certificate"]},
        "current_address": {"status": "missing", "value": null, "source_documents": ["utility_bill", "lease_agreement", "government_correspondence"]},
        "city_province_postal": {"status": "missing", "value": null, "source_documents": ["utility_bill", "lease_agreement", "government_correspondence"]},
        "marital_status": {"status": "missing", "value": null, "source_documents": ["marriage_certificate", "divorce_decree", "separation_agreement"]},
        "residency_status": {"status": "missing", "value": null, "source_documents": ["passport", "pr_card", "citizenship_certificate", "work_permit", "study_permit"]},
        "employee_name": {"status": "missing", "value": null, "source_documents": ["earnings_statement", "pay_stub"]},
        "employer_name": {"status": "missing", "value": null, "source_documents": ["earnings_statement", "pay_stub"]},
        "gross_pay": {"status": "missing", "value": null, "source_documents": ["earnings_statement", "pay_stub"]},
        "net_pay": {"status": "missing", "value": null, "source_documents": ["earnings_statement", "pay_stub"]},
        "account_holder_name": {"status": "missing", "value": null, "source_documents": ["bank_statement"]},
        "account_number": {"status": "missing", "value": null, "source_documents": ["bank_statement"]},
        "bank_name": {"status": "missing", "value": null, "source_documents": ["bank_statement"]},
        "closing_balance": {"status": "missing", "value": null, "source_documents": ["bank_statement"]},
        "opening_balance": {"status": "missing", "value": null, "source_documents": ["bank_statement"]},
        "statement_date": {"status": "missing", "value": null, "source_documents": ["bank_statement"]},
        "statement_period": {"status": "missing", "value": null, "source_documents": ["bank_statement"]}
    }'::jsonb,
    
    -- Nested structure for extracted fields
    extracted_fields JSONB DEFAULT '[]'::jsonb,
    
    -- Nested structure for uploaded documents
    uploaded_documents JSONB DEFAULT '[]'::jsonb,
    
    -- Completion percentage
    completion_percentage DECIMAL(5,2) DEFAULT 0.00
);

-- Create documents table (simplified)
CREATE TABLE documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    application_id VARCHAR(255) NOT NULL REFERENCES applications(application_id) ON DELETE CASCADE,
    document_id VARCHAR(255) NOT NULL,
    filename VARCHAR(255) NOT NULL,
    document_type VARCHAR(100) NOT NULL,
    confidence DECIMAL(3,2) DEFAULT 0.9,
    uploaded_at TIMESTAMP WITH TIME ZONE DEFAULT NOW(),
    textract_response TEXT,
    
    -- Store extracted fields as JSONB for this document
    extracted_fields JSONB DEFAULT '[]'::jsonb
);

-- Create indexes for better performance
CREATE INDEX idx_applications_application_id ON applications(application_id);
CREATE INDEX idx_documents_application_id ON documents(application_id);
CREATE INDEX idx_applications_required_fields ON applications USING GIN(required_fields);
CREATE INDEX idx_applications_extracted_fields ON applications USING GIN(extracted_fields);

-- Function to update the updated_at timestamp
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ language 'plpgsql';

-- Trigger to automatically update updated_at
CREATE TRIGGER update_applications_updated_at 
    BEFORE UPDATE ON applications 
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- Function to calculate completion percentage
CREATE OR REPLACE FUNCTION calculate_completion_percentage(app_id VARCHAR)
RETURNS DECIMAL(5,2) AS $$
DECLARE
    total_fields INTEGER;
    completed_fields INTEGER;
    calc_percentage DECIMAL(5,2);
    app_required_fields JSONB;
BEGIN
    -- Get the required_fields for this application
    SELECT required_fields INTO app_required_fields
    FROM applications 
    WHERE application_id = app_id;
    
    -- Count total fields
    SELECT jsonb_object_keys(app_required_fields)::INTEGER INTO total_fields;
    
    -- Count completed fields
    SELECT COUNT(*) INTO completed_fields
    FROM jsonb_each(app_required_fields) as fields(key, value)
    WHERE (value->>'status') = 'completed';
    
    IF total_fields = 0 THEN
        calc_percentage := 0.00;
    ELSE
        calc_percentage := ROUND((completed_fields::DECIMAL / total_fields::DECIMAL) * 100, 2);
    END IF;
    
    -- Update the completion percentage in the applications table
    UPDATE applications 
    SET completion_percentage = calc_percentage
    WHERE application_id = app_id;
    
    RETURN calc_percentage;
END;
$$ LANGUAGE plpgsql;

-- Function to update field status when extracted
CREATE OR REPLACE FUNCTION update_field_status_on_extraction()
RETURNS TRIGGER AS $$
DECLARE
    field_key TEXT;
    field_value JSONB;
    extracted_field JSONB;
BEGIN
    -- For each extracted field in the new document
    FOR extracted_field IN SELECT * FROM jsonb_array_elements(NEW.extracted_fields)
    LOOP
        field_key := extracted_field->>'field_name';
        
        -- Update the corresponding field in required_fields
        UPDATE applications 
        SET required_fields = jsonb_set(
            required_fields,
            ARRAY[field_key, 'status'],
            '"completed"'::jsonb
        )
        WHERE application_id = NEW.application_id
        AND required_fields ? field_key;
        
        -- Also update the value
        UPDATE applications 
        SET required_fields = jsonb_set(
            required_fields,
            ARRAY[field_key, 'value'],
            to_jsonb(extracted_field->>'value')
        )
        WHERE application_id = NEW.application_id
        AND required_fields ? field_key;
    END LOOP;
    
    -- Recalculate completion percentage
    PERFORM calculate_completion_percentage(NEW.application_id);
    
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

-- Trigger to update field status when documents are inserted
CREATE TRIGGER update_field_status_on_document_insert
    AFTER INSERT ON documents
    FOR EACH ROW EXECUTE FUNCTION update_field_status_on_extraction();

-- Function to initialize a new application
CREATE OR REPLACE FUNCTION initialize_application(app_id VARCHAR)
RETURNS VOID AS $$
BEGIN
    INSERT INTO applications (application_id) VALUES (app_id);
END;
$$ LANGUAGE plpgsql;

-- Function to get missing documents for an application
CREATE OR REPLACE FUNCTION get_missing_documents(app_id VARCHAR)
RETURNS TEXT[] AS $$
DECLARE
    missing_docs TEXT[] := ARRAY[]::TEXT[];
    field_key TEXT;
    field_data JSONB;
    source_docs TEXT[];
    doc_type TEXT;
    uploaded_types TEXT[];
    app_required_fields JSONB;
BEGIN
    -- Get uploaded document types
    SELECT ARRAY_AGG(document_type) INTO uploaded_types
    FROM documents 
    WHERE application_id = app_id;
    
    -- If no documents uploaded, set to empty array
    IF uploaded_types IS NULL THEN
        uploaded_types := ARRAY[]::TEXT[];
    END IF;
    
    -- Get the required_fields for this application
    SELECT required_fields INTO app_required_fields
    FROM applications 
    WHERE application_id = app_id;
    
    -- Check each required field
    FOR field_key, field_data IN 
        SELECT key, value FROM jsonb_each(app_required_fields)
    LOOP
        -- If field is missing, check its source documents
        IF (field_data->>'status') = 'missing' THEN
            source_docs := ARRAY(SELECT jsonb_array_elements_text(field_data->'source_documents'));
            
            -- Add source documents that haven't been uploaded
            FOREACH doc_type IN ARRAY source_docs
            LOOP
                IF NOT (doc_type = ANY(uploaded_types)) AND NOT (doc_type = ANY(missing_docs)) THEN
                    missing_docs := array_append(missing_docs, doc_type);
                END IF;
            END LOOP;
        END IF;
    END LOOP;
    
    RETURN missing_docs;
END;
$$ LANGUAGE plpgsql;
