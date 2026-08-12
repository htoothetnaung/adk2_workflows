from google.adk import Agent, Workflow, Event, Context
from google.adk.events import RequestInput
from google.adk.workflow import node
from pydantic import BaseModel, Field
from typing import Literal

class CustomerAssistantResponse(BaseModel):
    path: Literal["product_assist", "service_discount_assist"]

def process_input(node_input: str):
    yield Event(state={"user_input": node_input})

customer_assistant = Agent(
    name="customer_assistant",
    instruction="""
    You are to determine which path to route the user to based on their input: "{user_input}"
    """,
    output_key="customer_assistant_response",
    output_schema=CustomerAssistantResponse,
)

async def route_to_agent(ctx: Context):
    response = await ctx.run_node(customer_assistant, ctx.state["user_input"])
    if response["path"] == "product_assist":
        yield Event(route="product_assist")
    elif response["path"] == "service_discount_assist":
        yield Event(route="service_discount_assist")

product_assist_agent = Agent(
    name="product_assist_agent",
    instruction="""
    You are a product assist agent. You are responsible for helping the customer with their product questions.
    """,
)

service_discount_assist_agent = Agent(
    name="service_discount_assist_agent",
    instruction="""
    You are a service discount assist agent. You are responsible for helping the customer with their service discount questions.
    """,
)

