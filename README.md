# ev-charging-agent

require Python 3.12+

# steps
py -m venv .venv
.venv\Scripts\activate
pip install openai
pip install langchain
pip install langgraph    
pip install mcp
pip install langchain-mcp-adapters
pip install langchain-openai

pip freeze > requirements.txt

