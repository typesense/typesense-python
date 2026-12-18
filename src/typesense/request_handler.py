"""
This module provides functionality for handling HTTP requests in the Typesense client library.

Classes:
    - RequestHandler: Manages HTTP requests to the Typesense API (supports both sync and async).
    - SessionFunctionKwargs: Type for keyword arguments in session functions.

The RequestHandler class interacts with the Typesense API to manage HTTP requests,
handle authentication, and process responses. It provides methods to send requests,
normalize parameters, and handle errors. It supports both sync (httpx.Client) and async (httpx.AsyncClient) clients.

This module uses type hinting and is compatible with Python 3.11+ as well as earlier
versions through the use of the typing_extensions library.

Key Features:
- Handles authentication via API key
- Supports JSON and non-JSON responses
- Provides custom error handling for various HTTP status codes
- Normalizes boolean parameters for API requests
- Supports both sync (httpx.Client) and async (httpx.AsyncClient) HTTP clients

Note: This module sends requests with an httpx or httpx2 client, sync or async.
"""

import json
import sys
from types import MappingProxyType


if sys.version_info >= (3, 11):
    import typing
else:
    import typing_extensions as typing

from typesense.configuration import Configuration
from typesense.exceptions import (
    HTTPStatus0Error,
    ObjectAlreadyExists,
    ObjectNotFound,
    ObjectUnprocessable,
    RequestForbidden,
    RequestMalformed,
    RequestUnauthorized,
    ServerError,
    ServiceUnavailable,
    TypesenseClientError,
)
from typesense.http_backend import (
    ASYNC_CLIENT_TYPES,
    CLIENT_TYPES,
    AsyncClientType,
    SyncClientType,
    ResponseType,
    backend_errors,
)

_DECODING_ERRORS: typing.Final[typing.Tuple[typing.Type[Exception], ...]] = (
    json.JSONDecodeError,
    *backend_errors("DecodingError"),
)

TEntityDict = typing.TypeVar("TEntityDict")
TParams = typing.TypeVar("TParams", bound=typing.Mapping[str, object])
TBody = typing.TypeVar(
    "TBody", bound=typing.Union[str, bytes, typing.Mapping[str, typing.Any]]
)

# The query parameter values httpx accepts, once booleans are normalized to strings.
_QueryParams = typing.Mapping[
    str,
    typing.Union[
        str,
        int,
        float,
        bool,
        None,
        typing.Sequence[typing.Union[str, int, float, bool, None]],
    ],
]

_ERROR_CODE_MAP: typing.Mapping[str, typing.Type[TypesenseClientError]] = (
    MappingProxyType(
        {
            "0": HTTPStatus0Error,
            "400": RequestMalformed,
            "401": RequestUnauthorized,
            "403": RequestForbidden,
            "404": ObjectNotFound,
            "409": ObjectAlreadyExists,
            "422": ObjectUnprocessable,
            "500": ServerError,
            "503": ServiceUnavailable,
        },
    )
)


class SessionFunctionKwargs(typing.Generic[TParams, TBody], typing.TypedDict):
    """
    Type definition for keyword arguments used in request functions.

    This is an internal abstraction that gets converted to httpx's request parameters.
    The `data` field is converted to `content` when passed to httpx.

    Note: `verify` and `timeout` are set on the httpx client, not in request kwargs.
    However, we include them here for compatibility with the existing API.

    Attributes:
        params (Optional[Union[TParams, None]]): Query parameters for the request.
            Passed as `params` to httpx.

        data (Optional[Union[TBody, str, None]]): Body of the request.
            Converted to `content` (JSON string) when passed to httpx.

        headers (Optional[Dict[str, str]]): Headers for the request.
            Passed as `headers` to httpx.

        timeout (float): Timeout for the request in seconds.
            Set on the httpx client, not in request kwargs.

        verify (bool): Whether to verify SSL certificates.
            Set on the httpx client, not in request kwargs.
    """

    params: typing.NotRequired[typing.Union[TParams, None]]
    data: typing.NotRequired[
        typing.Union[TBody, str, typing.Dict[str, typing.Any], None]
    ]
    content: typing.NotRequired[typing.Union[str, bytes, None]]
    headers: typing.NotRequired[typing.Dict[str, str]]
    timeout: typing.NotRequired[float]


class RequestHandler:
    """
    Handles HTTP requests to the Typesense API (supports both sync and async using httpx).

    This class manages authentication, request sending, and response processing
    for interactions with the Typesense API. It can work with both sync (httpx.Client)
    and async (httpx.AsyncClient) HTTP clients.

    Attributes:
        api_key_header_name (str): The header name for the API key.
        config (Configuration): The configuration object for the Typesense client.
    """

    api_key_header_name: typing.Final[str] = "X-TYPESENSE-API-KEY"

    def __init__(self, config: Configuration):
        """
        Initialize the RequestHandler with a configuration.

        Args:
            config (Configuration): The configuration object for the Typesense client.
        """
        self.config = config

    @typing.overload
    def make_request(
        self,
        *,
        method: str,
        url: str,
        entity_type: typing.Type[TEntityDict],
        as_json: typing.Union[typing.Literal[True], typing.Literal[False]] = True,
        client: AsyncClientType,
        **kwargs: typing.Unpack[SessionFunctionKwargs[TParams, TBody]],
    ) -> typing.Coroutine[typing.Any, typing.Any, typing.Union[TEntityDict, str]]: ...

    @typing.overload
    def make_request(
        self,
        *,
        method: str,
        url: str,
        entity_type: typing.Type[TEntityDict],
        as_json: typing.Union[typing.Literal[True], typing.Literal[False]] = True,
        client: SyncClientType,
        **kwargs: typing.Unpack[SessionFunctionKwargs[TParams, TBody]],
    ) -> typing.Union[TEntityDict, str]: ...

    def make_request(
        self,
        *,
        method: str,
        url: str,
        entity_type: typing.Type[TEntityDict],
        as_json: typing.Union[typing.Literal[True], typing.Literal[False]] = True,
        client: typing.Union[SyncClientType, AsyncClientType],
        **kwargs: typing.Unpack[SessionFunctionKwargs[TParams, TBody]],
    ) -> typing.Union[
        TEntityDict,
        str,
        typing.Coroutine[typing.Any, typing.Any, typing.Union[TEntityDict, str]],
    ]:
        """
        Make an HTTP request to the Typesense API (supports both sync and async using httpx).

        Args:
            method (str): The HTTP method (e.g., "GET", "POST", "PUT", "PATCH", "DELETE").

            url (str): The URL to send the request to.

            entity_type (Type[TEntityDict]): The expected type of the response entity.

            as_json (bool): Whether to return the response as JSON. Defaults to True.

            client: The httpx client to use (httpx.Client for sync, httpx.AsyncClient for async).

            kwargs: Additional keyword arguments for the request.

        Returns:
            Union[TEntityDict, str]: The response, either as a JSON object or a string.
            If using AsyncClient, returns a coroutine.

        Raises:
            TypesenseClientError: If the API returns an error response.
        """
        request_kwargs = self.build_request_kwargs(**kwargs)

        if isinstance(client, ASYNC_CLIENT_TYPES):
            return self._make_async_request(
                method, url, entity_type, as_json, client, **request_kwargs
            )
        if isinstance(client, CLIENT_TYPES):
            return self._make_sync_request(
                method, url, entity_type, as_json, client, **request_kwargs
            )
        raise TypeError("`client` must be an httpx or httpx2 client.")

    def _make_sync_request(
        self,
        method: str,
        url: str,
        entity_type: typing.Type[TEntityDict],
        as_json: bool,
        client: SyncClientType,
        **request_kwargs: typing.Unpack[SessionFunctionKwargs[TParams, TBody]],
    ) -> typing.Union[TEntityDict, str]:
        """Make a synchronous HTTP request using httpx.Client."""
        params: typing.Union[TParams, None] = request_kwargs.get("params")
        content: typing.Union[str, bytes, None] = request_kwargs.get("content")
        headers: typing.Dict[str, str] = request_kwargs.get("headers", {})

        response: ResponseType = client.request(
            method,
            url,
            params=typing.cast(typing.Optional[_QueryParams], params),
            content=content,
            headers=headers,
        )

        self.raise_for_status(response)

        if as_json:
            res: TEntityDict = typing.cast(TEntityDict, response.json())
            return res

        return response.text

    async def _make_async_request(
        self,
        method: str,
        url: str,
        entity_type: typing.Type[TEntityDict],
        as_json: bool,
        client: AsyncClientType,
        **request_kwargs: typing.Unpack[SessionFunctionKwargs[TParams, TBody]],
    ) -> typing.Union[TEntityDict, str]:
        """Make an asynchronous HTTP request using httpx.AsyncClient."""
        params: typing.Union[TParams, None] = request_kwargs.get("params")
        content: typing.Union[str, bytes, None] = request_kwargs.get("content")
        headers: typing.Dict[str, str] = request_kwargs.get("headers", {})

        response: ResponseType = await client.request(
            method,
            url,
            params=typing.cast(typing.Optional[_QueryParams], params),
            content=content,
            headers=headers,
        )

        self.raise_for_status(response)

        if as_json:
            res: TEntityDict = typing.cast(TEntityDict, response.json())
            return res

        return response.text

    def build_request_kwargs(
        self,
        **kwargs: typing.Unpack[SessionFunctionKwargs[TParams, TBody]],
    ) -> SessionFunctionKwargs[TParams, TBody]:
        """
        Build the headers, query parameters and body for a request.

        Args:
            kwargs: The request's ``params`` and ``data``.

        Returns:
            SessionFunctionKwargs: The ``headers``, ``params`` and ``content`` to send.
        """
        headers = {
            self.api_key_header_name: self.config.api_key,
        }
        headers.update(self.config.additional_headers)

        request_kwargs: SessionFunctionKwargs[TParams, TBody] = typing.cast(
            SessionFunctionKwargs[TParams, TBody],
            {
                "headers": headers,
                "timeout": self.config.connection_timeout_seconds,
            },
        )

        if params := kwargs.get("params"):
            self.normalize_params(params)
            request_kwargs["params"] = params

        if (body := kwargs.get("data")) is not None:
            request_kwargs["content"] = (
                body if isinstance(body, (str, bytes)) else json.dumps(body)
            )

        return request_kwargs

    def raise_for_status(self, response: ResponseType) -> None:
        """
        Raise the client error matching a non-2xx response.

        The response body must already be read.

        Args:
            response (httpx.Response | httpx2.Response): The API response.

        Raises:
            TypesenseClientError: If the response status is not 2xx.
        """
        if response.status_code < 200 or response.status_code >= 300:
            error_message = self._get_error_message(response)
            raise self._get_exception(response.status_code)(
                response.status_code,
                error_message,
            )

    @staticmethod
    def normalize_params(params: typing.Mapping[str, object]) -> None:
        """
        Normalize boolean parameters in the request, in place.

        Args:
            params (Mapping[str, object]): The parameters to normalize. They are
                typed as read-only so TypedDict parameters are accepted, but must
                be a ``dict`` at runtime.

        Raises:
            ValueError: If params is not a dictionary.
        """
        if not isinstance(params, dict):
            raise ValueError("Params must be a dictionary.")
        for key, parameter_value in params.items():
            if isinstance(parameter_value, bool):
                params[key] = str(parameter_value).lower()

    @staticmethod
    def _get_error_message(response: ResponseType) -> str:
        """
        Extract the error message from an API response.

        Args:
            response (httpx.Response | httpx2.Response): The API response.

        Returns:
            str: The extracted error message or a default message.
        """
        content_type = response.headers.get("Content-Type", "")
        if content_type.startswith("application/json"):
            try:
                payload = response.json()
            except _DECODING_ERRORS:
                return f"API error: Invalid JSON response: {response.text}"
            if isinstance(payload, dict):
                return typing.cast(str, payload.get("message", "API error."))
            return f"API error. {response.text}"
        if response.text:
            return f"API error. {response.text}"
        return f"Unknown API error. Full Response: {response}"

    @staticmethod
    def _get_exception(http_code: int) -> typing.Type[TypesenseClientError]:
        """
        Map an HTTP status code to the appropriate exception type.

        Any 5xx code without a dedicated exception (e.g. 502, 504 from a proxy
        in front of a restarting node) maps to ServerError, so the request is
        retried on another node.

        Args:
            http_code (int): The HTTP status code.

        Returns:
            Type[TypesenseClientError]: The exception type corresponding to the status code.
        """
        default = ServerError if 500 <= http_code <= 599 else TypesenseClientError
        return _ERROR_CODE_MAP.get(str(http_code), default)
