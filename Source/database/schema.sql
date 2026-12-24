-- SQL Server schema for the research-paper MVP.
CREATE TABLE documents (
    id INT IDENTITY(1,1) PRIMARY KEY,
    title NVARCHAR(500) NOT NULL,
    authors NVARCHAR(1000) NULL,
    publication_year INT NULL,
    source_url NVARCHAR(2048) NULL,
    doi NVARCHAR(255) NULL,
    file_name NVARCHAR(255) NULL,
    created_at DATETIMEOFFSET NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE document_chunks (
    id INT IDENTITY(1,1) PRIMARY KEY,
    document_id INT NOT NULL,
    chunk_index INT NOT NULL,
    page_number INT NULL,
    text NVARCHAR(MAX) NOT NULL,
    embedding_json NVARCHAR(MAX) NULL,
    created_at DATETIMEOFFSET NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_document_chunks_documents FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);
CREATE INDEX IX_document_chunks_document_id ON document_chunks(document_id);

CREATE TABLE search_queries (
    id INT IDENTITY(1,1) PRIMARY KEY,
    query_text NVARCHAR(2000) NOT NULL,
    created_at DATETIMEOFFSET NOT NULL DEFAULT SYSUTCDATETIME()
);

CREATE TABLE search_results (
    id INT IDENTITY(1,1) PRIMARY KEY,
    search_id INT NOT NULL,
    chunk_id INT NOT NULL,
    rank INT NOT NULL,
    score FLOAT NOT NULL,
    CONSTRAINT FK_search_results_queries FOREIGN KEY (search_id) REFERENCES search_queries(id) ON DELETE CASCADE,
    CONSTRAINT FK_search_results_chunks FOREIGN KEY (chunk_id) REFERENCES document_chunks(id) ON DELETE CASCADE
);
CREATE INDEX IX_search_results_search_id ON search_results(search_id);

CREATE TABLE analyses (
    id INT IDENTITY(1,1) PRIMARY KEY,
    document_id INT NOT NULL,
    model_name NVARCHAR(200) NOT NULL,
    result_json NVARCHAR(MAX) NOT NULL,
    created_at DATETIMEOFFSET NOT NULL DEFAULT SYSUTCDATETIME(),
    CONSTRAINT FK_analyses_documents FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE
);
CREATE INDEX IX_analyses_document_id ON analyses(document_id);
