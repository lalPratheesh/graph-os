import os

from dotenv import load_dotenv
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_google_genai import ChatGoogleGenerativeAI

load_dotenv()

GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY")
DEFAULT_LLM_MODEL = os.environ.get("LLM_MODEL")

if not GOOGLE_API_KEY:
    raise ValueError("GOOGLE_API_KEY environment variable is not set.")
if not DEFAULT_LLM_MODEL:
    raise ValueError("LLM_MODEL environment variable is not set.")

prompt = ChatPromptTemplate.from_messages([
    ("system", "{system_prompt_text}"),
    MessagesPlaceholder(variable_name="messages"),
])


def create_gemini_chat_completion(
    system_prompt_text: str,
    messages,
    tools,
    model: str | None = None,
):
    selected_model = model or DEFAULT_LLM_MODEL
    gemini_model = ChatGoogleGenerativeAI(
        model=selected_model,
        google_api_key=GOOGLE_API_KEY,
    )
    gemini_model_with_tools = gemini_model.bind_tools(tools)
    llm_chain = prompt | gemini_model_with_tools

    return llm_chain.invoke({
        "system_prompt_text": system_prompt_text,
        "messages": messages,
    })
