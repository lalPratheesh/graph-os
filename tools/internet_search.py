import os
from dotenv import load_dotenv
from tavily import TavilyClient
from langchain_core.tools import tool

load_dotenv()
TAVILY_API_KEY = os.environ.get("TAVILY_API_KEY")
tavily_client = TavilyClient(api_key=TAVILY_API_KEY)

@tool
def internet_search(query: str):
    """Useful for when you need to answer questions about current events. Input should be a search query, and the output will be a summary of the relevant information from the web."""
    try:
        # The Tavily client performs standard HTTP requests in-process, eliminating multiprocessing process creation latency.
        return tavily_client.search(query)
    except Exception as e:
        return f"Error executing search: {str(e)}"
