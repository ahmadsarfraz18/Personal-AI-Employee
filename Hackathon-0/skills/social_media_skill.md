# Social Media Skill

## Overview
The Social Media Skill enables the AI Employee to manage social media presence on LinkedIn, Twitter/X, and Facebook.

## Capabilities

### LinkedIn
- Post updates/articles
- Send connection requests
- Send messages
- React to posts
- Fetch feed

### Twitter/X
- Post tweets
- Reply to tweets
- Retweet
- Like tweets
- Fetch timeline

### Facebook
- Post to page
- Post to group
- Send messages
- Fetch page insights

## Configuration

Required environment variables:
```
# LinkedIn
LINKEDIN_SESSION_PATH=/path/to/linkedin_session

# Twitter
TWITTER_API_KEY=your_api_key
TWITTER_API_SECRET=your_api_secret
TWITTER_ACCESS_TOKEN=your_access_token
TWITTER_ACCESS_SECRET=your_access_secret

# Facebook
FACEBOOK_PAGE_ID=your_page_id
FACEBOOK_ACCESS_TOKEN=your_access_token
```

## Implementation

### LinkedIn Post
```python
from skills.social_media_skill import SocialMediaSkill

skill = SocialMediaSkill()
result = skill.linkedin_post(
    content="Exciting news!",
    article_url=None,
    visibility="public"
)
```

### Twitter Post
```python
result = skill.twitter_post(
    text="Hello from AI Employee!",
    media_paths=None,
    reply_to=None
)
```

### Send LinkedIn Message
```python
result = skill.linkedin_message(
    profile_urn="urn:li:person:xxxxx",
    message="Great connecting with you!"
)
```

## Error Handling

- Uses exponential backoff for retry on failure
- Queues failed posts for later retry
- Categorizes failures (API, Auth, Rate Limit)
- Logs all operations for audit
- Supports graceful degradation when APIs unavailable

## Approval Requirements

| Action | Approval Required |
|--------|------------------|
| Read operations | No |
| Like/React | No |
| Repost/Retweet | No |
| New post | May require |
| Reply to user | May require |
| Send connection request | No |
| Send direct message | May require |
| Delete post | Yes |

## Logging

All social media operations are logged to the audit system with:
- Actor: SocialMedia_Agent
- Source: linkedin/twitter/facebook
- Parameters: (sanitized)
- Result: success/failure

## Rate Limits

| Platform | Limits |
|----------|--------|
| LinkedIn | ~100 posts/day, 30 connection requests/day |
| Twitter | 50 tweets/hour |
| Facebook | 100 posts/day |

## Related Skills
- Human_Approval_Gatekeeper_Skill
- MCP_Executor_Skill
- LinkedIn_Watcher