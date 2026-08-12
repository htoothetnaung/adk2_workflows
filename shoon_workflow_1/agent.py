from google.adk import Agent, Event, Runner, Workflow, Context
from google.adk.workflow import JoinNode, node

agent_1 = Agent(
    name="agent_1",
    description="Agent 1",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="Your only task is to generate agent_2, agent_3, or agent_4 based on user input. nothing more.",
    output_key="input",
)

@node
def route(input, ctx: Context):
    if input == "agent_2":
        return Event(route="agent_2")
    elif input == "agent_3":
        return Event(route="agent_3")
    elif input == "agent_4":
        return Event(route="agent_4")

agent_2 = Agent(
    name="agent_2",
    description="Agent 2",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

agent_3 = Agent(
    name="agent_3",
    description="Agent 3",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

agent_4 = Agent(
    name="agent_4",
    description="Agent 4",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

agent_2_3_4_join = JoinNode(
    name="agent_2_3_4_join",
)

agent_5 = Agent(
    name="agent_5",
    description="Agent 5",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

sub_workflow_1_agent_1 = Agent(
    name="sub_workflow_1_agent_1",
    description="Sub Workflow 1 Agent 1",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

sub_workflow_1_agent_2 = Agent(
    name="sub_workflow_1_agent_2",
    description="Sub Workflow 1 Agent 2",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

sub_workflow_1 = Workflow(
    name="sub_workflow_1",
    description="Sub Workflow 1",
    edges=[("START", sub_workflow_1_agent_1, sub_workflow_1_agent_2)],
)

sub_workflow_2_agent_1 = Agent(
    name="sub_workflow_1_agent_1",
    description="Sub Workflow 1 Agent 1",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

sub_workflow_2_agent_2 = Agent(
    name="sub_workflow_1_agent_2",
    description="Sub Workflow 1 Agent 2",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

sub_workflow_2 = Workflow(
    name="sub_workflow_2",
    description="Sub Workflow 2",
    edges=[("START", sub_workflow_2_agent_1, sub_workflow_2_agent_2)],
)

agent_6 = Agent(
    name="agent_6",
    description="Agent 6",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

agent_7 = Agent(
    name="agent_7",
    description="Agent 7",
    tools=[],
    model="gemini-3.5-flash-lite",
    instruction="You are a helpful assistant.",
)

agent_5_sub_wf_1_2_agent_7_join = JoinNode(
    name="agent_5_sub_wf_1_2_agent_7_join",
)

agent_2_3_join = JoinNode(
    name="agent_2_3_join",
)

agent_4_5_join = JoinNode(
    name="agent_4_5_join",
)

# root_agent = Workflow(
#     name="root_agent",
#     description="Root Agent",
#     edges=[
#         ("START", agent_1),
#         (agent_1, agent_2, agent_2_3_4_join),
#         (agent_1, agent_3, agent_2_3_4_join),
#         (agent_1, agent_4, agent_2_3_4_join),
#         (agent_2_3_4_join, agent_5),
#         (agent_4, agent_5, agent_5_sub_wf_1_2_agent_7_join),
#         (agent_4, sub_workflow_1, agent_5_sub_wf_1_2_agent_7_join),
#         (agent_4, sub_workflow_2, agent_7, agent_5_sub_wf_1_2_agent_7_join),
#         (agent_5_sub_wf_1_2_agent_7_join, agent_6),
#     ],
# )

# root_agent = Workflow(
#     name="root_agent",
#     description="Root Agent",
#     edges=[
#         ("START", agent_1),
#         (agent_1, route, {"agent_2": agent_2, "agent_3": agent_3, "agent_4": sub_workflow_1}),
#         (agent_2, agent_2_3_join),
#         (agent_3, agent_2_3_join),
#         (agent_2_3_join, agent_4),
#         (sub_workflow_1, agent_5),
#         (agent_4, agent_4_5_join),
#         (agent_5, agent_4_5_join),
#         (agent_4_5_join, agent_6),
#     ]
# )

root_agent = Workflow(
    name="root_agent",
    description="Root Agent",
    edges=[
        ("START", agent_1),
        (agent_1, route, {"agent_2": agent_2, "agent_3": agent_3, "agent_4": sub_workflow_1}),
        (agent_2, agent_4),
        (agent_3, agent_4),
        (sub_workflow_1, agent_5),
        (agent_4, agent_6),
        (agent_5, agent_6),
    ]
)