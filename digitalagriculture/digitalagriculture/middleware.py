import base64
import environ

env = environ.Env()
class OAuth2ClientCredentialMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):

        if request.path == '/o/token/' and request.method == 'POST':

            client_id = env('OAUTH2_CLIENT_ID')
            client_secret = env('OAUTH2_CLIENT_SECRET')

            if client_id and client_secret:

                auth_str = f"{client_id}:{client_secret}"
                encoded_auth = base64.b64encode(
                    auth_str.encode()
                ).decode()

                if 'HTTP_AUTHORIZATION' not in request.META:
                    request.META['HTTP_AUTHORIZATION'] = (
                        f'Basic {encoded_auth}'
                    )

        return self.get_response(request)