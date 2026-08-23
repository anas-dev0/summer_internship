from pydantic import BaseModel


class user_prompt(BaseModel):
    prompt : str