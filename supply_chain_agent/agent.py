from google.adk import Agent, Workflow, Event, Context
from google.adk.workflow import node
from pydantic import BaseModel
from openinference.instrumentation.google_adk import GoogleADKInstrumentor
from langfuse import get_client
from typing import Literal

# langfuse = get_client()
# if langfuse.auth_check():
#     print("Langfuse client is authenticated and ready!")
# else:
#     print("Authentication failed. Please check your credentials and host.")
GoogleADKInstrumentor().instrument()

def store_input(node_input: str):
    yield Event(state={"input": node_input})

class ContentAnalysis(BaseModel):
    content_analysis: Literal["market_pulse", "ops_insight", "demand_sense", "weather_reporting", "chart"]

content_analyzer = Agent(
    name="content_analyzer",
    description="Content Analyzer Agent",
    instruction="You are a content analyzer agent. You are responsible for analyzing the content of the user's request and determining which agent to route the request to.",
    output_schema=ContentAnalysis,
)

@node(rerun_on_resume=True)
async def route_content(context: Context):
    analysis = await context.run_node(content_analyzer, context.state["input"])
    if analysis["content_analysis"] == "market_pulse":
        yield Event(output="Routing to market_pulse agent", route="market_pulse")
    elif analysis["content_analysis"] == "ops_insight":
        yield Event(output="Routing to ops_insight agent", route="ops_insight")
    elif analysis["content_analysis"] == "demand_sense":
        yield Event(output="Routing to demand_sense agent", route="demand_sense")
    elif analysis["content_analysis"] == "weather_reporting":
        yield Event(output="Routing to weather_reporting agent", route="weather_reporting")
    elif analysis["content_analysis"] == "chart":
        yield Event(output="Routing to chart agent", route="chart")

market_pulse_agent = Agent(
    name="market_pulse_agent",
    description="Market Pulse Agent",
    instruction="You are a market pulse agent. You are responsible for analyzing the market pulse and providing a report on the market pulse according to the user's input {input}."
)

ops_insight_agent = Agent(
    name="ops_insight_agent",
    description="Ops Insight Agent",
    instruction="You are a ops insight agent. You are responsible for analyzing the ops insight and providing a report on the ops insight according to the user's input {input}."
)

demand_sense_agent = Agent(
    name="demand_sense_agent",
    description="Demand Sense Agent",
    instruction="You are a demand sense agent. You are responsible for analyzing the demand sense and providing a report on the demand sense according to the user's input {input}."
)

weather_reporting_agent = Agent(
    name="weather_reporting_agent",
    description="Weather Reporting Agent",
    instruction="You are a weather reporting agent. You are responsible for analyzing the weather reporting and providing a report on the weather reporting according to the user's input {input}."
)

chart_agent = Agent(
    name="chart_agent",
    description="Chart Agent",
    instruction="You are a chart agent. You are responsible for analyzing the chart and providing a report on the chart according to the user's input {input}."
)

root_agent = Workflow(
    name="root_agent",
    edges=[
        ("START", store_input, content_analyzer, route_content),
        (route_content,
            {
                "market_pulse": market_pulse_agent,
                "ops_insight": ops_insight_agent,
                "demand_sense": demand_sense_agent,
                "weather_reporting": weather_reporting_agent,
                "chart": chart_agent,
            }
        )
    ]
)