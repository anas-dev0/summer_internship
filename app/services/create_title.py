from app.services.ingestion_workflow.verifcation import llm


def generate_title(first_prompt : str ):
    llm_prompt = f"generate a conversation title based on this user's first prompt , you should only respond with the title chosen nothing more : {first_prompt}"
    result = llm.invoke(llm_prompt)
    return result.content