import argparse
import asyncio
from pathlib import Path
from agent.react_agent import main as react_agent
from agent.plan_execute_agent import main as plan_agent
from data.load_data import load_data

ROOT = Path(__file__).resolve().parent

AGENTS = {"react": react_agent, "plan": plan_agent}


def parse_args():
   parser = argparse.ArgumentParser(description="Ask questions about your EV charging data.")
   parser.add_argument("--agent", choices=AGENTS, default="react",
                       help="react = ReAct chat loop (default), plan = plan-and-execute (single question)")
   # parse_known_args: leave agent-specific flags (--info, --tools, --forget) in sys.argv for the agents
   args, _ = parser.parse_known_args()
   return args


async def main(agent: str):
   load_data()  # sync call is fine here; it runs once before the chat starts

   print(f"Hello! Ask questions about your charging. (agent: {agent})")
   await AGENTS[agent]()

if __name__ == "__main__":
   asyncio.run(main(parse_args().agent))
