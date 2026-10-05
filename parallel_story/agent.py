from google.adk import Agent, Workflow
from google.adk.workflow import JoinNode

write_character = Agent(
    name="character_writer",
    instruction="From the user request, write a one-paragraph character sketch.",
    output_schema=str,
    output_key="character",
)

write_setting = Agent(
    name="setting_writer",
    instruction="From the user request, write a one-paragraph setting.",
    output_schema=str,
    output_key="setting",
)

write_plot = Agent(
    name="plot_writer",
    instruction="From the user request, write a one-paragraph plot.",
    output_schema=str,
    output_key="plot",
)

join_drafts = JoinNode(name="join_drafts")

combine_story = Agent(
    name="story_combiner",
    instruction="Combine the character, setting, and plot notes into one short story.",
)

root_agent = Workflow(
    name="parallel_story",
    edges=[
        (
            "START",
            (write_character, write_setting, write_plot),
            join_drafts,
            combine_story,
        ),
    ],
)
