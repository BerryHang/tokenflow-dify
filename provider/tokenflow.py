from dify_plugin import ModelProvider

from gateway import validate_key


class TokenFlowProvider(ModelProvider):
    def validate_provider_credentials(self, credentials: dict) -> None:
        validate_key(credentials)
