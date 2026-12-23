# LLM Data Enrichment Feature

## Overview

The LLM Data Enrichment feature powers the intelligence behind www.rescuedogs.me by transforming basic dog information from rescue organizations into comprehensive, searchable profiles. This AI-powered system analyzes raw descriptions in multiple languages, generates personality insights, and creates structured data that enables sophisticated matching between dogs and potential adopters.

### Key Capabilities

- **Automated Profile Generation**: Converts raw dog descriptions into structured profiles with 97%+ success rate
- **Multi-language Support**: Processes descriptions in German, French, Spanish, and other languages
- **Smart Matching**: Enables personality-based filtering and compatibility assessment
- **Swipe Interface**: Powers the Tinder-like swipe feature with AI-generated insights
- **Cost Efficiency**: ~$0.0012 per dog with the model pinned to `openai/gpt-6-luna`

## Architecture

### System Components

```
┌─────────────────────────────────────────────────────────────┐
│                        DATA SOURCES                          │
├─────────────────────────────────────────────────────────────┤
│  Web Scrapers → Raw Data → PostgreSQL (animals table)       │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    LLM ENRICHMENT PIPELINE                   │
├─────────────────────────────────────────────────────────────┤
│  services/llm/                                              │
│  ├── dog_profiler.py         # Main orchestrator           │
│  ├── prompt_builder.py        # Organization templates      │
│  ├── llm_client.py           # OpenRouter API              │
│  ├── normalizers/            # Data standardization        │
│  └── database_updater.py     # JSONB persistence           │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                     ENRICHED DATABASE                        │
├─────────────────────────────────────────────────────────────┤
│  animals.dog_profiler_data (JSONB)                          │
│  ├── personality_traits[]                                   │
│  ├── energy_level                                          │
│  ├── trainability                                          │
│  ├── experience_level                                      │
│  └── compatibility metrics                                 │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│                    FRONTEND FEATURES                         │
├─────────────────────────────────────────────────────────────┤
│  • Personality Filters                                      │
│  • Swipe Matching                                          │
│  • Compatibility Scores                                     │
│  • Experience Requirements                                  │
│  • Care Complexity Analysis                                │
└─────────────────────────────────────────────────────────────┘
```

## How It Works

### 1. Data Collection Phase

Scrapers collect raw dog data from rescue organizations:

```python
# Example raw data from scraper
{
    'name': 'Max',
    'breed': 'German Shepherd Mix',
    'age_text': '2 years old',
    'properties': {
        'description': 'Max ist ein freundlicher Hund der gerne spielt...',
        'good_with_kids': True
    }
}
```

### 2. Profile Generation Phase

The LLM pipeline processes each dog through several stages:

#### a. Prompt Building
Organization-specific templates are loaded from `prompts/organizations/{org_name}.yaml`:

```yaml
system_prompt: |
  You are an expert dog behaviorist analyzing rescue dogs.
  Generate structured profiles focusing on personality and compatibility.

extraction_prompt: |
  Analyze this dog and create a comprehensive profile:
  Name: {name}
  Breed: {breed}
  Description: {description}
```

#### b. LLM Processing
Sends structured prompts to OpenRouter, which routes to a model per request:

```python
# DogProfilerPipeline processes dogs
pipeline = DogProfilerPipeline(organization_id=11)
profile = await pipeline.process_dog(dog_data)
```

#### c. Data Normalization
Standardizes LLM output using specialized normalizers:

- **Behavioral Normalizers**: Standardize energy levels, trainability
- **Compatibility Normalizers**: Process good_with_kids/dogs/cats
- **Utility Normalizers**: Clean special needs, format lists

### 3. Data Storage

Enriched profiles stored in PostgreSQL JSONB column:

```json
{
  "description": "Max is a friendly, energetic companion who loves to play and explore.",
  "personality_traits": ["playful", "loyal", "energetic", "friendly", "curious"],
  "energy_level": "high",
  "trainability": "moderate",
  "experience_level": "intermediate",
  "grooming_needs": "moderate",
  "exercise_needs": "high",
  "good_with_kids": true,
  "good_with_dogs": true,
  "good_with_cats": false,
  "special_needs": ["needs secure fencing", "may pull on leash"],
  "ideal_home": "Active family with yard and time for training",
  "profiled_at": "2024-08-20T10:30:00Z",
  "model_used": "google/gemini-3.7-flash",
  "quality_score": 92.5
}
```

### 4. Frontend Features Enabled

#### Favorites: what the saved dogs share
`frontend/src/utils/favoritesInCommon.ts` lists what every saved dog has in
common (energy, experience level, home type, shared personality traits, plus
rescue, size, age and companions). A line appears only when every dog's data
backs it: nothing is averaged, and one dog with the value missing drops the
line (#498).

#### Swipe Interface
Powers the Tinder-like swipe feature with AI insights:

- Shows personality traits prominently
- Displays energy/trainability meters
- Highlights compatibility factors
- Suggests ideal home situations

## Integration Points

### 1. Scraper Integration

`BaseScraper` delegates to `scrapers/enrichment/llm_handler.py`, which profiles
newly collected dogs, plus up to 10 stored dogs still without a profile
(`_profiling_backlog`, #622), for any organization enabled in
`configs/llm_organizations.yaml`. Each run in which a dog's profile fails on a
bad answer about that dog (a validation error, or a truncated, empty or
unparseable answer) adds one to `llm_processing_flags.profile_failed_runs`. An
OpenRouter outage (429, 5xx, timeout, transport) doesn't count, nor does a run
in which every one of several dogs failed (a model or prompt regression, as in
#409). A saved profile clears the count. After 3 (`MAX_PROFILE_FAILED_RUNS`,
#633), the backlog stops retrying the dog, and the run log names it. Sentry gets
one error when a dog reaches the cap. `generate-profiles --ids` still profiles
it. After fixing the cause, clear the count with
`UPDATE animals SET llm_processing_flags = llm_processing_flags - 'profile_failed_runs' WHERE id = ...`.

```python
# scrapers/enrichment/llm_handler.py
pipeline = DogProfilerPipeline(organization_id=llm_org_id, dry_run=False, connection_pool=self.connection_pool)
results = asyncio.run(pipeline.process_batch(dogs_to_profile, batch_size=5))  # saves each batch
```

### 2. Management Commands

Manual profiling via command line:

```bash
# Profile dogs for an organization
python management/config_commands.py profile --org-id 11 --limit 10

# Generate profiles for all unprofiled dogs
python management/llm_commands.py generate-profiles
```

### 3. API Endpoints

REST API for enrichment coverage reporting:

```python
# api/routes/llm.py
GET  /api/llm/stats          # Processing statistics
```

Enrichment itself runs from the scraper cron and the `llm` management
commands, not over HTTP.

### 4. Database Queries

Frontend queries enriched data:

```sql
-- Get dogs with personality traits
SELECT
    name,
    breed,
    dog_profiler_data->>'personality_traits' as traits,
    dog_profiler_data->>'energy_level' as energy
FROM animals
WHERE dog_profiler_data IS NOT NULL
AND dog_profiler_data->>'energy_level' = 'high'
```

## Configuration

### Organization Setup

Each rescue organization requires:

1. **Configuration Entry** (`configs/llm_organizations.yaml`):
```yaml
organizations:
  11:
    name: "Tierschutzverein Europa"
    prompt_file: "tierschutzverein_europa.yaml"
    source_language: "de"
    target_language: "en"
    enabled: true
```

2. **Prompt Template** (`prompts/organizations/{name}.yaml`):
```yaml
metadata:
  version: "1.0.0"
  organization: "Tierschutzverein Europa"

system_prompt: |
  You are analyzing dogs from a German rescue organization.
  Focus on personality, behavior, and adoption requirements.

extraction_prompt: |
  Create a structured profile for this dog...
```

### Environment Variables

```bash
# Required
OPENROUTER_API_KEY=sk-or-v1-xxxxx

# Optional
LLM_DEFAULT_MODEL=openai/gpt-6-luna        # Also the code default
LLM_COST_TIER=medium                       # Only used when LLM_DEFAULT_MODEL=openrouter/auto
```

## Component Details

### DogProfilerPipeline

**Purpose:** Main orchestrator for the profiling process

**Key Methods:**
- `process_dog(dog_data)` - Profile single dog with retry logic
- `process_batch(dogs, batch_size)` - Process multiple dogs concurrently and save each batch
- `save_results(results)` - Persist to database and purge the dogs' pages (called by `process_batch`)
- `get_statistics()` - Processing metrics

**Complexity:** O(n) for batch processing where n = number of dogs

### PromptBuilder

**Purpose:** Constructs organization-specific prompts from templates

**Key Methods:**
- `build_prompt(dog_data)` - Create user prompt with dog data
- `build_messages(dog_data, prompt_adjustment)` - Full message list for API
- `get_prompt_version()` - Template version tracking

**Dependencies:** Requires prompt template file for organization

### OrganizationConfigLoader

**Purpose:** Manages organization configurations and prompt mappings

**Key Methods:**
- `load_config(org_id)` - Get organization configuration
- `get_supported_organizations()` - List configured orgs
- `reload()` - Force refresh configurations

**Singleton Pattern:** Access via `get_config_loader()`

### LLMClient

**Purpose:** Handles OpenRouter API communication

**Key Features:**
- Automatic JSON extraction from responses
- Request/response logging
- Timeout handling
- Error propagation for retry logic

### ExtractedProfileNormalizer

**Purpose:** Normalizes LLM output to match schema requirements

**Normalization Rules:**
- Energy levels: Maps variations to standard enums
- Experience levels: Standardizes terminology
- Boolean conversion: Handles various text representations
- List processing: Ensures proper array formatting

### RetryHandler

**Purpose:** Implements exponential backoff with model fallback

**Configuration:**
```python
RetryConfig(
    max_attempts=3,
    initial_delay=2.0,
    backoff_factor=2.0,
    fallback_models=[self.model],
)
```

### DatabaseUpdater

**Purpose:** Updates PostgreSQL with profiler results

**Features:**
- Batch updates for efficiency
- JSONB column handling
- Transaction management
- Dry-run support

## Quality Assurance

### Success Metrics

- **Processing Success Rate**: 97%+ (with automatic retries)
- **Quality Score Average**: 85-95% per profile
- **Cost per Dog**: ~$0.0012 (pinned `openai/gpt-6-luna`)
- **Processing Time**: about 8 seconds per dog
- **Batch Efficiency**: 5 dogs concurrent

### Retry Logic

Implements exponential backoff with model fallback:

```python
RetryConfig(
    max_attempts=3,
    initial_delay=2.0,
    backoff_factor=2.0,
    fallback_models=[self.model],
)
```

Retries stay on the configured model. OpenRouter already fails over between
providers serving that model, so there is no cross-model fallback.

### Model choice

Production pins `LLM_DEFAULT_MODEL=openai/gpt-6-luna` (2026-12-23, #837). Models
were compared through the real pipeline on 48 dogs from all 12 rescues. Two or
three strong models, shown the rescue's text and the profiles in random order without
names, counted the claims the text doesn't support. The table has the four models
that did all 48 dogs, with Claude Sonnet 5.6 as judge; every judge put Gemini 3.8 Flash last.

| model | $/dog | profiled | false claims per dog | dogs missing something an adopter must know |
| --- | ---: | ---: | ---: | ---: |
| `openai/gpt-6-luna` | 0.0012 | 48/48 | 0.40 | 2 |
| `anthropic/claude-haiku-5.5` | 0.0021 | 48/48 | 0.48 | 5 |
| `mistralai/mistral-5-flash` | 0.0013 | 48/48 | 0.50 | 3 |
| `google/gemini-3.8-flash` (before) | 0.0064 | 48/48 | 1.56 | 9 |

Four others did the first 24 dogs only (Gemini 4 Hydrogen, GLM 5.3 Flash, Muse
Ember 1.1, DeepSeek V4.1 Flash) and none made fewer false claims than Luna. Free models are no option:
`intellect-4:free` and `glm-5.3:free` answered every request with "rate-limited
upstream", and `particle-1:free` and `nemotron-3.5-super-vl:free` didn't finish
24 dogs in seven minutes. Never use `openrouter/auto`: it produced two silent failure classes
(reasoning-only endpoints rejecting disabled reasoning, and reasoning models
truncating the JSON answer).

The judges saw `medical_needs` and `special_needs` too, which the site doesn't
show. So every prompt also ends with `MUST_KNOW_RULE` (`prompt_builder.py`):
illness, a disability, biting, and "no other pets or children" go in the
description; an age limit for children is `older_children`, adults only is "no".

### Taglines

`services/llm/tagline.py` holds the rule every prompt ends with (one specific, true
detail from the rescue's text, no stock phrases, or null) and `clean_tagline`,
which leaves out a tagline that is too long or has a stock phrase. A dog without
one simply has none; the site shows the rest of the profile.

### Data Validation

All profiles validated against Pydantic schemas:

```python
class DogProfilerData(BaseModel):
    personality_traits: List[str] = Field(min_items=3, max_items=5)
    energy_level: EnergyLevel
    trainability: TrainabilityLevel
    experience_level: ExperienceLevel
    # ... additional fields
```

## Performance Optimization

### Batch Processing

Processes dogs in configurable batches:

```python
# Process 5 dogs concurrently
async def process_batch(dogs, batch_size=5):
    for i in range(0, len(dogs), batch_size):
        batch = dogs[i:i+batch_size]
        profiles = await asyncio.gather(*[process_dog(d) for d in batch])
        await save_results(profiles)  # before the next batch, so a crash costs one batch
```

### Caching Strategy

- Organization configs cached in memory
- Prompt templates loaded once per session
- Database connection pooling for efficiency

### Token Usage

Optimized prompts for cost efficiency:

- Average input: ~3,400 tokens
- Average output: ~1,750 tokens, reasoning included
- Cost: ~$0.0013 per dog

## Monitoring

### Database Statistics

```sql
-- Profile coverage by organization
SELECT
    o.name,
    COUNT(a.id) as total_dogs,
    COUNT(a.dog_profiler_data) as profiled,
    ROUND(100.0 * COUNT(a.dog_profiler_data) / COUNT(*), 1) as coverage_pct
FROM animals a
JOIN organizations o ON a.organization_id = o.id
WHERE a.status = 'available'
GROUP BY o.name
ORDER BY coverage_pct DESC;
```

### Sentry Integration

All LLM operations monitored via Sentry:

- Error tracking for API failures
- Performance monitoring for slow operations
- Custom tags for organization/model tracking

## Frontend Implementation

### Key Components

```typescript
// Types
frontend/src/types/dogProfiler.ts         # Type definitions

// Utils
frontend/src/utils/dogProfilerAnalyzer.ts # Analysis functions

// Components
frontend/src/components/dogs/detail/DogStory.tsx       # Description, quirk, character, likes
frontend/src/components/dogs/detail/DogFactsPanel.tsx  # Lives with, energy, training, experience
frontend/src/utils/dogStory.ts                         # Tells each fact once

// Pages
frontend/src/app/swipe/page.tsx          # Swipe interface
frontend/src/utils/favoritesInCommon.ts  # What saved dogs share
```

### User Experience Features

1. **The story**: the description in full, then the quirk, character and likes as
   plain text. `dogStory.ts` drops whatever the tagline, the description or
   "Lives with" has already said, because the profile's fields overlap
2. **Lives with**: children, dogs and cats
3. **Good to know**: energy, training and experience in words. "Moderate"
   trainability is left out: it is the profile's middle answer and says nothing

## Testing

### Backend Tests

```bash
# Unit tests
pytest tests/services/llm/test_dog_profiler_schema.py -v
pytest tests/services/llm/test_prompt_builder.py -v
pytest tests/services/llm/test_organization_config_loader.py -v

# Integration test
pytest tests/api/test_llm_security_simple.py -v
```

### Frontend Tests

```bash
# Component tests
pnpm jest --testPathPatterns "dogStory|DogStory" --watchAll=false
pnpm jest --testPathPatterns "dogProfilerAnalyzer" --watchAll=false
```

## Future Enhancements

### Planned Features

1. **Multi-language Profiles**: Generate profiles in user's preferred language
2. **Behavioral Predictions**: ML models trained on adoption outcomes
3. **Custom Scoring Rubrics**: Organization-specific quality metrics
4. **Real-time Updates**: Webhook notifications for profile completion
5. **A/B Testing Framework**: Compare different prompt strategies

### Potential Integrations

- **Adoption Applications**: Pre-fill based on compatibility
- **Email Notifications**: Alert users to matching dogs
- **Social Sharing**: Generate shareable dog profiles
- **Partner APIs**: Share enriched data with partner sites

## Troubleshooting

### Common Issues

1. **No LLM configuration for organization**
   - Add organization to `configs/llm_organizations.yaml`
   - Create prompt template in `prompts/organizations/`

2. **API rate limiting**
   - Reduce batch size in configuration
   - Implement additional delays between batches

3. **Low quality scores**
   - Review and optimize prompt templates
   - Ensure descriptions have sufficient detail

4. **Missing profiles in frontend**
   - Verify `dog_profiler_data` column populated
   - Check frontend type definitions match schema

## Impact

### Site Metrics

- **1,500+ active dogs** enriched with AI profiles
- **20+ daily users** using personality-based search
- **97% profile coverage** for active dogs

### User Benefits

- **Better Matches**: Users find dogs matching their lifestyle
- **Informed Decisions**: Clear understanding of care requirements
- **Reduced Returns**: Better compatibility assessment upfront
- **Discovery**: Surface dogs that might be overlooked

## Conclusion

The LLM Data Enrichment feature transforms www.rescuedogs.me from a simple listing site into an intelligent matching platform. By leveraging AI to understand each dog's unique personality and needs, we help connect rescue dogs with their perfect families while reducing the burden on rescue organizations.

The system's modular design allows easy addition of new organizations, continuous improvement of profile quality, and expansion into new features as the site grows.

---

**Last Updated**: 2026-02-25
**Related Docs**: [Architecture Reference](../technical/architecture.md)