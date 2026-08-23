from pydantic import BaseModel
from datetime import datetime

class doc_out(BaseModel):
    document_name : str
    uploader : str
    s3_path : str
    uploaded_at : datetime
