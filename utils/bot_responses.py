"""
Module containing bot responses in English.
All bot text messages should be defined here.
"""

# Welcome Messages
WELCOME_MESSAGE = """💘*Thanks for trusting us. We will deliver.*💘

_Before we start, we must know..._

Are you 18+?🤔"""

AGE_CONFIRMATION = "Are you 18 years or older?"

AGE_YES = """💘*Alright. Now, another question.*💘

1️⃣ What is your gender?👩‍❤️‍👨"""

AGE_NO = """💘*Oops...*💘

Sorry, this bot is only for adults😭

_But we will really appreciate if you return when you grow up._"""

# Registration Messages
GENDER_SELECTED = """💘*OK. Let's get acquainted.*💘

2️⃣ Please, send us your real name.😇"""

NAME_INVALID = "Please enter a valid name (minimum 2 characters, no digits)"

NAME_ACCEPTED = """💘*Almost there. One last request.*💘

3️⃣Record a story about yourself!🎥
You can do a video message with your face or a voice message🎤
Remember - _everything you say may be used to give you a better match_
You might want mention your age, university, major, hobbies, favorite  musical genres and movies. _In general, any personal trait you want us to take into account._"""

# Media Messages
MEDIA_REQUIRED = "Please send a voice message or a circle video."

MEDIA_PROCESSING = "Processing your video... Please wait."

MEDIA_NO_FACE = "Your face is not visible throughout the video. Please record a video where your face is clearly visible."

MEDIA_SHORT = "You said too little... Tell us more!"

MEDIA_SUCCESS = """💘 *Perfect! Your voice message sounds amazing!*💘

4️⃣ Now, please share a photo of yourself with a clear face view.

✨ Remember, authenticity attracts authentic connections!"""

# Completion Messages
REGISTRATION_COMPLETE = """💘 *Congratulations!!* 💘
Your profile has been successfully created. ✅ 
Now - let's start the search and let the AI do its thing🚀"""

# Error Messages
ERROR_NO_USERNAME = """⚠️ To use this bot, you need to set a username in your Telegram settings.

1. Go to Settings → Edit Profile
2. Set a username
3. Return to this chat and type /start again

A username is required for other users to be able to contact you."""

ERROR_MISSING_FIELDS = "⚠️ Registration error: Missing required information: {}. Please start over with /start"

ERROR_PROCESSING = "Error processing your message. Please try again."

# Profile Editing Messages
EDIT_PROFILE = "What would you like to edit?"

DELETE_PROFILE_CONFIRM = "Are you sure you want to delete your profile? This action cannot be undone."

DELETE_PROFILE_CANCELLED = "Profile deletion cancelled. Returning to the main menu."

DELETE_PROFILE_SUCCESS = "Your profile has been successfully deleted ☑️\nType /start to create a new profile 🥹"

# Admin Messages
STATS_MESSAGE = "User Statistics:\n{}"

# Profile View Messages
PROFILE_VIEW_OWN = """💘 *Your Profile:* 💘
🗣Name: {}
👩‍❤️‍👨Gender: {}"""

PROFILE_VIEW_ACTIONS = "What would you like to do with your profile?"

PROFILE_VIEW_NO_MATCHES = "No matching profiles found. Please try again later."

PROFILE_VIEW_NO_MORE = "No more profiles to view today. Come back tomorrow!"

PROFILE_VIEW_QUESTION = "What would you like to do with this profile?"

# Profile Action Buttons
BUTTON_LIKE = "Like"
BUTTON_SKIP = "Skip"
BUTTON_DELETE_PROFILE = "Delete Profile"
BUTTON_BACK_TO_MENU = "Back to Menu"
BUTTON_VIEW_PROFILES = "View Profiles"
BUTTON_EDIT_PROFILE = "Edit Profile"
BUTTON_CHAT = "Chat"
BUTTON_END_COMMUNICATION = "End Communication"

# Rating Messages
RATING_MESSAGE = """😔 Unfortunately, {} has decided to end communication with you and is now looking for someone new. 💔

Please rate your conversation with this person. ⭐️
We ask you to rate the quality of the interaction✍️::

⭐ 1 - It was awful! They violated the rules of the platform. They should be banned.
⭐ 2 - They are toxic as hell. Generally speaking, they are a bad person
⭐ 3 - Meh... I mean... they are not bad, but... I was looking for something better, maybe???
⭐ 4 - They were alright but... they are just not the one. There was no spark...
⭐ 5 - They are great! We are just too different. I hope they'll find someone amazing!"""

RATING_MESSAGE_MATCHED = """😔 Unfortunately, {} has decided to end communication with you and is now looking for someone new. 💔

Please rate your conversation with this person. ⭐️
We ask you to rate the quality of the interaction✍️::

⭐ 1 - It was awful! They violated the rules of the platform. They should be banned.
⭐ 2 - They are toxic as hell. Generally speaking, they are a bad person
⭐ 3 - Meh... I mean... they are not bad, but... I was looking for something better, maybe???
⭐ 4 - They were alright but... they are just not the one. There was no spark...
⭐ 5 - They are great! We are just too different. I hope they'll find someone amazing!"""

RATING_END_INITIATOR = "Thank you for your rating!"
RATING_END_PARTNER = "Thank you for your rating!"
RATING_THANK_YOU = "Thank you for your rating!"

# Match Messages
MATCH_FOUND_PARTNER = """🎉 *Match Found!* 🎉

You and {} have liked each other! 💘

Now you can start chatting and get to know each other better! 💬"""

MATCH_FOUND = """🎉 *Match Found!* 🎉

You and {} have liked each other! 💘

Now you can start chatting and get to know each other better! 💬"""

MATCH_ENDED = "Communication with {} has been ended."

# Search Messages
SEARCH_STARTED = "🔍 Starting search for matches..."
SEARCH_CANCELLED = "Search cancelled. Returning to main menu."
SEARCH_NO_MATCHES = "No matches found at the moment. Please try again later."
INTEREST_SEARCH_MESSAGE = """💘 Interest-Based Search Mode Activated! 💘
Our AI is analyzing your voice patterns to find your intellectual soulmate!
The neural network is comparing your unique interests with other active users right now...
It may take some time ⏰...
Did you know?
• Voice-based matching has a 3x higher compatibility rate
• Users who express their interests clearly find deeper connections
• 92% of our successful couples share similar neural patterns"""
INTEREST_SEARCH_WAITING_MESSAGE = "No matches found yet. We'll keep searching for someone with similar interests. You can cancel the search at any time."

# Profile View Messages
PROFILE_VIEW_MATCHED = "You have matched with {}! 💘"
PROFILE_VIEW_LIKED = "You have liked {}'s profile! 💘"
PROFILE_VIEW_SKIPPED = "Profile skipped. Looking for next match..."

# Stats Group Messages
NEW_PROFILE_NOTIFICATION = """🆕 New Profile Created!
Gender: {}
{}"""

# Profile Info Messages
PROFILE_INFO = """💘 *Your Profile:* 💘
*Name:* {}
*Gender:* {}"""

# Button Texts
BUTTON_YES_18 = "✅ Yes, I am 18+"
BUTTON_NO_18 = "❌ No, I am under 18"
BUTTON_FEMALE = "👩 Female"
BUTTON_MALE = "👨 Male"
BUTTON_EDIT_NAME = "Edit Name"
BUTTON_EDIT_GENDER = "Edit Gender"
BUTTON_EDIT_MEDIA = "Edit Media"
BUTTON_YES_DELETE = "Yes, delete my profile"
BUTTON_NO_DELETE = "No, keep my profile"

# Video Processing Messages
VIDEO_CREATING = "Creating your video message..."
VIDEO_ERROR = "An error occurred while creating video. Please try again."
VIDEO_SUCCESS = "Video successfully created and sent!"

# Error Handling Messages
ERROR_GENERAL = "An error occurred. Please try again."
ERROR_PROFILE_CREATION = "Произошла ошибка при создании профиля. Пожалуйста, попробуйте снова."
ERROR_NOTIFICATION = "Ошибка при отправке уведомления в группу: {}"

# Communication Messages
COMMUNICATION_ENDED = "✅ Communication has been successfully ended. You can now search for new matches."
COMMUNICATION_ENDED_PARTNER = "😔 Your partner has ended the communication. You can now search for new matches."
COMMUNICATION_ENDED_ERROR = "❌ An error occurred while ending communication. Please try again."

# Menu Messages
BACK_TO_MENU_MESSAGE = "Returning to main menu..."
MENU_ACTION_MESSAGE = "What would you like to do?"

# Chat Messages
CHAT_STARTED = "Chat started! You can now communicate with your match."
CHAT_ENDED = "Chat ended. Thank you for your time!"
CHAT_ENDED_PARTNER = "Your partner has ended the chat."
CHAT_ENDED_ERROR = "An error occurred while ending the chat." 