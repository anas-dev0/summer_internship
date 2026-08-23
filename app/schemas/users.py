from pydantic import BaseModel



class UserRegister(BaseModel):
    full_name: str
    email : str
    password : str

class UserOut(BaseModel):
    full_name : str