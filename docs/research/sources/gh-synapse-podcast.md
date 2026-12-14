# gh-synapse-podcast

- title: Synapse podcast commands
- publisher: Synapse
- url: https://raw.githubusercontent.com/Malaybhai11/synapse/main/commands/podcast_commands.py
- raw_sha256: 98d3c7d3d96c9258d5f24b7ae381fb37652811fe5400afcdd2e17f8ec5fb980e

## Passage 1
- locator: "8. Generate podcast using podcast-creator"

> result = await create_podcast( content=input_data.content, briefing=briefing, episode_name=input_data.episode_name, output_dir=str(output_dir), speaker_config=speaker_profile.name, episode_profile=episode_profile.name, )

## Passage 2
- locator: "Create the record for the episode and associate with the ongoing command"

> configure("speakers_config", {"profiles": speaker_profiles_dict}) configure("episode_config", {"profiles": episode_profiles_dict})

## Passage 3
- locator: "3. Resolve model configs with credentials"

> outline_provider, outline_model_name, outline_config = ( await episode_profile.resolve_outline_config() ) transcript_provider, transcript_model_name, transcript_config = ( await episode_profile.resolve_transcript_config() ) tts_provider, tts_model_name, tts_config = ( await speaker_profile.resolve_tts_config() )

## Claim

Synapse podcast generation resolves TTS configuration per speaker/episode profile and delegates synthesis to the podcast-creator library.

## Stop

Covers only what the passages above state; anything beyond the quoted text is not established by this source.
