import asyncio
from pathlib import Path
from agent.react_agent import main as react_agent 
from data.load_data import load_data

ROOT = Path(__file__).resolve().parent


async def main():
   load_data()  # sync call is fine here; it runs once before the chat starts

   print("Hello! Ask questions about your charging.")
   await react_agent()

if __name__ == "__main__":
   asyncio.run(main())