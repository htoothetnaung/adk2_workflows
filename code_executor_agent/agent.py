from google.adk import Agent
from google.adk.code_executors.container_code_executor import ContainerCodeExecutor

code_executor = ContainerCodeExecutor(
    image="node:20-slim"
)

root_agent = Agent(
    name="root_agent",
    model="gemini-3.8-flash",
    instruction="When asked a math problem, write Python code to compute the exact result.",
    code_executor=code_executor,
)