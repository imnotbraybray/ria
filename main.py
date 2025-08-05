import os
import discord
from discord import app_commands
from discord.ext import commands
import asyncio

# Configuration variables for the bot
TOKEN = "MTQwMjE2NzQyNDY3NzE4MzYzMQ.GGC2CV.3o_SGlNMcIgXSGEEMsLCfZaZHyFu7W-47ngtwY"
APPEALS_CHANNEL_ID = 123456789012345678
MODERATOR_ROLE_ID = 123456789012345678
APPEALS_CATEGORY_ID = 123456789012345678 # New category for appeal channels

intents = discord.Intents.default()
intents.members = True
intents.message_content = True

bot = commands.Bot(command_prefix="!", intents=intents)
active_appeals = {}

# View for the persistent panel button
class AppealPanelView(discord.ui.View):
    def __init__(self, questions):
        super().__init__(timeout=None)
        self.questions = questions

    @discord.ui.button(label="Submit Ban Appeal", style=discord.ButtonStyle.green, custom_id="appeal_button")
    async def appeal_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(AppealModal(self.questions))

# Modal for the ban appeal form
class AppealModal(discord.ui.Modal, title="Ban Appeal Form"):
    def __init__(self, questions):
        super().__init__()
        self.questions = questions
        self.inputs = {}
        for i, question in enumerate(questions):
            text_input = discord.ui.TextInput(
                label=f"Question {i+1}",
                placeholder=question,
                style=discord.TextStyle.paragraph
            )
            self.add_item(text_input)
            self.inputs[question] = text_input

    async def on_submit(self, interaction: discord.Interaction):
        answers = "\n".join([f"**{q}**\n{a.value}" for q, a in self.inputs.items()])
        embed = discord.Embed(
            title=f"New Ban Appeal from {interaction.user}",
            description=answers,
            color=discord.Color.blue()
        )
        appeals_channel = bot.get_channel(APPEALS_CHANNEL_ID)
        if appeals_channel:
            await appeals_channel.send(embed=embed)
            await interaction.response.send_message("Your appeal has been submitted successfully!", ephemeral=True)
        else:
            await interaction.response.send_message("Error: Appeals channel not found.", ephemeral=True)

# Helper function to get moderator role
def get_moderator_role(guild):
    return guild.get_role(MODERATOR_ROLE_ID)

# Helper function to create an appeal channel
async def create_appeal_channel(guild, user):
    moderator_role = get_moderator_role(guild)
    if not moderator_role:
        print("Moderator role not found.")
        return None

    # Channel permissions for the new appeal channel
    overwrites = {
        guild.default_role: discord.PermissionOverwrite(read_messages=False),
        user: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        moderator_role: discord.PermissionOverwrite(read_messages=True, send_messages=True),
        bot.user: discord.PermissionOverwrite(read_messages=True, send_messages=True)
    }

    appeals_category = discord.utils.get(guild.categories, id=APPEALS_CATEGORY_ID)
    if not appeals_category:
        appeals_category = await guild.create_category("Appeals")
        print(f"Created a new category with ID: {appeals_category.id}")

    channel_name = f"appeal-{user.name}-{user.discriminator}"
    new_channel = await guild.create_text_channel(
        channel_name,
        overwrites=overwrites,
        category=appeals_category
    )
    return new_channel

@bot.event
async def on_ready():
    print(f"{bot.user} is online and ready.")
    await bot.tree.sync()

# Slash command to create the appeal panel
@bot.tree.command(name="panel", description="Create an appeal panel with a custom form.")
@app_commands.checks.has_role(MODERATOR_ROLE_ID)
@app_commands.describe(questions="Separate each question with a newline.")
async def create_panel(interaction: discord.Interaction, questions: str):
    questions_list = questions.split('\n')
    view = AppealPanelView(questions_list)
    await interaction.response.send_message(
        "Click the button below to start your ban appeal.",
        view=view
    )

# Slash command for a user to start a new appeal
@bot.tree.command(name="start_appeal", description="Start a private appeal with moderators.")
async def start_appeal(interaction: discord.Interaction):
    user = interaction.user
    guild = interaction.guild

    if user.id in active_appeals:
        channel_id = active_appeals[user.id]
        return await interaction.response.send_message(
            f"You already have an active appeal in <#{channel_id}>.",
            ephemeral=True
        )

    channel = await create_appeal_channel(guild, user)
    if not channel:
        return await interaction.response.send_message(
            "An error occurred while creating your appeal channel. Please contact a server admin.",
            ephemeral=True
        )

    active_appeals[user.id] = channel.id
    embed = discord.Embed(
        title="Appeal Started",
        description=f"Your private appeal channel is <#{channel.id}>. A moderator will be with you shortly.",
        color=discord.Color.blue()
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)
    await channel.send(
        f"Welcome {user.mention}. Please state your appeal. "
        f"{get_moderator_role(guild).mention} will be notified shortly."
    )

# Moderator command to close an appeal channel
@bot.tree.command(name="close_appeal", description="Close the current appeal channel.")
@app_commands.checks.has_role(MODERATOR_ROLE_ID)
async def close_appeal(interaction: discord.Interaction):
    channel = interaction.channel
    is_appeal_channel = any(user_id for user_id, ch_id in active_appeals.items() if ch_id == channel.id)

    if not is_appeal_channel:
        return await interaction.response.send_message(
            "This is not a registered appeal channel.",
            ephemeral=True
        )

    for user_id, ch_id in list(active_appeals.items()):
        if ch_id == channel.id:
            del active_appeals[user_id]
            break

    await interaction.response.send_message("This appeal channel will be deleted in a few seconds.")
    await asyncio.sleep(5)
    await channel.delete()

# Moderator command to reply in an appeal channel
@bot.tree.command(name="reply_appeal", description="Reply to the user in an appeal channel.")
@app_commands.checks.has_role(MODERATOR_ROLE_ID)
@app_commands.describe(message="The message to send to the user.")
async def reply_appeal(interaction: discord.Interaction, message: str):
    channel = interaction.channel
    if channel.id not in active_appeals.values():
        return await interaction.response.send_message(
            "This is not an active appeal channel.",
            ephemeral=True
        )

    await channel.send(f"**Moderator Reply:** {message}")
    await interaction.response.send_message("Reply sent.", ephemeral=True)

# Error handler for the panel command
@create_panel.error
@start_appeal.error
@close_appeal.error
@reply_appeal.error
async def on_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.MissingRole):
        await interaction.response.send_message(
            "You do not have the required role to use this command.",
            ephemeral=True
        )
    else:
        await interaction.response.send_message(f"An unexpected error occurred: {error}", ephemeral=True)

# Main entry point
if __name__ == "__main__":
    bot.run(TOKEN)
