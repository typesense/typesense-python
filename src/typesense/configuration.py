"""
This module provides configuration management for the Typesense Instance.

Classes:
    - Config: Handles loading and accessing configuration settings.
    - Node: Represents a node in the Typesense cluster.

Functions:
    - load_config: Loads configuration from a file.
    - get_setting: Retrieves a specific setting from the configuration.
    - set_setting: Updates a specific setting in the configuration.

Exceptions:
    - ConfigError: Custom exception for configuration-related errors.
"""

import ssl
import sys
import time

if sys.version_info >= (3, 11):
    import typing
else:
    import typing_extensions as typing

from urllib.parse import urlparse

from typesense.exceptions import ConfigError
from typesense.logger import logger


class NodeConfigDict(typing.TypedDict):
    """
    A dictionary that represents the configuration for a node in the Typesense cluster.

    Attributes:
        host (str): The host name of the node.
        port (int): The port number of the node.
        path (str, optional): The path of the node.
        protocol (typing.Literal['http', 'https'] | str): The protocol of the node.
    """

    host: str
    port: int
    path: typing.NotRequired[str]
    protocol: typing.Union[typing.Literal["http", "https"], str]


class ConfigDict(typing.TypedDict):
    """
    A dictionary that represents the configuration for the Typesense client.

    Attributes:
        nodes (list[typing.Union[str, NodeConfigDict]]): A list of dictionaries or URLs that
            represent the nodes in the cluster.

        nearest_node (typing.Union[str, NodeConfigDict]): A dictionary or URL
            that represents the nearest node to the client.

        api_key (str): The API key to use for authentication.

        num_retries (int): The number of retries to attempt before failing.

        retry_interval_seconds (float): The interval in seconds between retries.

        interval_seconds (int): Deprecated alias of ``retry_interval_seconds``.

        healthcheck_interval_seconds (int): The interval in seconds between
            health checks.

        verify (bool | str | ssl.SSLContext): Whether to verify the SSL
            certificate. Pass a CA bundle path or an ``ssl.SSLContext`` to verify
            against custom certificates. Defaults to ``True``.

        timeout_seconds (int, deprecated): The connection timeout in seconds.

        master_node (typing.Union[str, NodeConfigDict], deprecated): A dictionary or
            URL that represents the master node.

        additional_headers (dict): Additional headers to include in the request.

        read_replica_nodes (list[typing.Union[str, NodeConfigDict]], deprecated): A list of
            dictionaries or URLs that represent the read replica nodes.

        connection_timeout_seconds (float): The connection timeout in seconds.

        suppress_deprecation_warnings (bool): Whether to suppress deprecation warnings.

        pool_timeout_seconds (float): How long a request waits for a free connection
            in the pool before raising ``httpx.PoolTimeout``. Defaults to
            ``connection_timeout_seconds``. Setting it lower than
            ``connection_timeout_seconds`` makes the httpcore connection leak
            (encode/httpcore#1093) more likely under load.

        max_connections (int | None): The maximum number of connections in the
            pool, or ``None`` for no limit. With a lower ``max_concurrent_requests``,
            it also limits open streaming exports to ``max_connections -
            max_concurrent_requests``, so that exports cannot take the connections
            requests need. Further exports wait for one to close. Defaults to 100.

        max_keepalive_connections (int): The maximum number of idle connections
            kept alive in the pool. Defaults to 20.

        max_concurrent_requests (int): The maximum number of requests in flight at
            once; further requests wait for a slot. Keep it below
            ``max_connections`` so a burst of slow requests cannot exhaust the pool.
            A streaming export holds a slot only until its response headers arrive.
            Defaults to no limit.

        stream_read_timeout_seconds (float): How long a streaming conversation
            search or document export waits for the next chunk before raising
            ``httpx.ReadTimeout``. Replaces the read timeout for streaming requests
            only, since the first chunk arrives only once the LLM starts answering
            or the server has found the documents to export. Time spent between
            reads does not count. Defaults to 60, the server's own limit for an LLM
            response.
    """

    nodes: typing.List[typing.Union[str, NodeConfigDict]]
    nearest_node: typing.NotRequired[typing.Union[str, NodeConfigDict]]
    api_key: str
    num_retries: typing.NotRequired[int]
    retry_interval_seconds: typing.NotRequired[float]
    interval_seconds: typing.NotRequired[int]  # deprecated alias
    healthcheck_interval_seconds: typing.NotRequired[int]
    verify: typing.NotRequired[typing.Union[bool, str, ssl.SSLContext]]
    timeout_seconds: typing.NotRequired[int]  # deprecated
    master_node: typing.NotRequired[typing.Union[str, NodeConfigDict]]  # deprecated
    additional_headers: typing.NotRequired[typing.Dict[str, str]]
    read_replica_nodes: typing.NotRequired[
        typing.List[typing.Union[str, NodeConfigDict]]
    ]  # deprecated
    connection_timeout_seconds: typing.NotRequired[float]
    suppress_deprecation_warnings: typing.NotRequired[bool]
    pool_timeout_seconds: typing.NotRequired[float]
    max_connections: typing.NotRequired[typing.Optional[int]]
    max_keepalive_connections: typing.NotRequired[int]
    max_concurrent_requests: typing.NotRequired[int]
    stream_read_timeout_seconds: typing.NotRequired[float]


class Node:
    """
    Class for representing a node in the Typesense cluster.

    Attributes:
        host (str): The host name of the node.
        port (str | int): The port number of the node.
        path (str): The path of the node.
        protocol (typing.Literal['http', 'https'] | str): The protocol of the node.
        healthy (bool): Whether the node is healthy or not.
    """

    def __init__(
        self,
        host: str,
        port: typing.Union[str, int],
        path: str,
        protocol: typing.Union[typing.Literal["http", "https"], str],
    ) -> None:
        """
        Initialize a Node object with the specified host, port, path, and protocol.

        Args:
            host (str): The host name of the node.
            port (str | int): The port number of the node.
            path (str): The path of the node.
            protocol (typing.Literal['http', 'https'] | str): The protocol of the node.
        """
        self.host = host
        self.port = port
        self.path = path
        self.protocol = protocol

        # Used to skip bad hosts
        self.healthy = True

        # Used to track the last time this node was accessed
        self.last_access_ts: int = int(time.time())

    @classmethod
    def from_url(cls, url: str) -> "Node":
        """
        Initialize a Node object from a URL string.

        Args:
            url (str): The URL string to parse.

        Returns:
            Node: The Node object created from the URL string.

        Raises:
            ConfigError: If the URL does not contain the host name, port number, or protocol.
        """
        parsed = urlparse(url)
        if not parsed.hostname:
            raise ConfigError("Node URL does not contain the host name.")
        try:
            port = parsed.port
        except ValueError:
            # urlparse raises a bare ValueError for a non-numeric or
            # out-of-range port; report it like the other malformed
            # node URLs instead of leaking the stdlib error.
            raise ConfigError("Node URL contains an invalid port.") from None
        if not port:
            raise ConfigError("Node URL does not contain the port.")
        if not parsed.scheme:
            raise ConfigError("Node URL does not contain the protocol.")

        return cls(parsed.hostname, port, parsed.path, parsed.scheme)

    def url(self) -> str:
        """
        Generate the URL of the node.

        Returns:
            str: The URL of the node
        """
        host = str(self.host)
        if ":" in host and not host.startswith("["):
            # IPv6 literals must be enclosed in brackets in a URL.
            host = f"[{host}]"
        return f"{self.protocol}://{host}:{self.port}{self.path}"


class Configuration:
    """
    Class for managing the configuration settings for the Typesense client.

    Attributes:
        nodes (list[Node]): A list of Node objects representing the nodes in the cluster.
        nearest_node (Node | None): The nearest node to the client.
        api_key (str): The API key to use for authentication.
        connection_timeout_seconds (float): The connection timeout in seconds.
        num_retries (int): The number of retries to attempt before failing.
        retry_interval_seconds (float): The interval in seconds between retries.
        healthcheck_interval_seconds (int): The interval in seconds between health checks.
        verify (bool | str | ssl.SSLContext): Whether to verify the SSL certificate.
        pool_timeout_seconds (float): How long to wait for a free pooled connection.
        max_connections (int | None): The maximum number of pooled connections.
        max_keepalive_connections (int): The maximum number of idle pooled connections.
        max_concurrent_requests (int | None): The maximum number of requests in flight.
        stream_read_timeout_seconds (float): How long a stream waits for its next chunk.
    """

    def __init__(
        self,
        config_dict: ConfigDict,
    ) -> None:
        """
        Initialize a Configuration object with the specified configuration settings.

        Args:
            config_dict (ConfigDict): A dictionary containing the configuration settings.
        """
        self.validations = ConfigurationValidations
        self.validations.show_deprecation_warnings(config_dict)
        self.validations.validate_config_dict(config_dict)

        self.nodes: typing.List[Node] = [
            self._initialize_nodes(node) for node in config_dict["nodes"]
        ]

        nearest_node = config_dict.get("nearest_node", None)

        self.nearest_node = self._handle_nearest_node(nearest_node)
        self.api_key = config_dict.get("api_key", " ")
        self.connection_timeout_seconds = config_dict.get(
            "connection_timeout_seconds",
            config_dict.get("timeout_seconds", 3.0),
        )
        self.num_retries = config_dict.get("num_retries", 3)
        # ``interval_seconds`` is the historically documented key; ``retry_interval_seconds``
        # is what this attribute is named. Honor both so the documented spelling works too.
        self.retry_interval_seconds = config_dict.get(
            "retry_interval_seconds",
            config_dict.get("interval_seconds", 1.0),
        )
        self.healthcheck_interval_seconds = config_dict.get(
            "healthcheck_interval_seconds",
            60,
        )
        self.verify = config_dict.get("verify", True)
        self.additional_headers = config_dict.get("additional_headers", {})
        self.suppress_deprecation_warnings = config_dict.get(
            "suppress_deprecation_warnings", False
        )
        self.pool_timeout_seconds = config_dict.get(
            "pool_timeout_seconds",
            self.connection_timeout_seconds,
        )
        self.max_connections: typing.Optional[int] = config_dict.get(
            "max_connections",
            100,
        )
        self.max_keepalive_connections = config_dict.get(
            "max_keepalive_connections",
            20,
        )
        self.max_concurrent_requests: typing.Optional[int] = config_dict.get(
            "max_concurrent_requests",
        )
        self.stream_read_timeout_seconds = config_dict.get(
            "stream_read_timeout_seconds",
            60.0,
        )

    def _handle_nearest_node(
        self,
        nearest_node: typing.Union[str, NodeConfigDict, None],
    ) -> typing.Union[Node, None]:
        """
        Handle the nearest node configuration.

        Args:
            nearest_node (str | NodeConfigDict): The nearest node configuration.

        Returns:
            Node | None: The nearest node object if it exists, None otherwise.
        """
        if nearest_node is None:
            return None
        return self._initialize_nodes(nearest_node)

    def _initialize_nodes(
        self,
        node: typing.Union[str, NodeConfigDict],
    ) -> Node:
        """
        Handle the initialization of a node.

        Args:
            node (Node): The node to initialize.

        Returns:
            Node: The initialized node.
        """
        if isinstance(node, str):
            return Node.from_url(node)

        return Node(
            node["host"],
            node["port"],
            node.get("path", ""),
            node["protocol"],
        )


class ConfigurationValidations:
    """Class for validating the configuration dictionary."""

    @staticmethod
    def validate_config_dict(config_dict: ConfigDict) -> None:
        """
        Validate the configuration dictionary to ensure it contains the required fields.

        Args:
            config_dict (ConfigDict): The configuration dictionary to validate.

        Raises:
            ConfigError: If the configuration dictionary is missing required fields.
        """
        ConfigurationValidations.validate_required_config_fields(config_dict)
        ConfigurationValidations.validate_nodes(config_dict["nodes"])

        nearest_node = config_dict.get("nearest_node", None)
        if nearest_node:
            ConfigurationValidations.validate_nearest_node(nearest_node)

        ConfigurationValidations.validate_connection_pool(config_dict)
        ConfigurationValidations.validate_retry_and_timeout(config_dict)

    @staticmethod
    def validate_connection_pool(config_dict: ConfigDict) -> None:
        """
        Validate the connection pool and concurrency settings.

        Args:
            config_dict (ConfigDict): The configuration dictionary to validate.

        Raises:
            ConfigError: If a pool or concurrency setting is out of range.
        """
        positive_settings: typing.Dict[str, typing.Optional[float]] = {
            "pool_timeout_seconds": config_dict.get("pool_timeout_seconds"),
            "max_connections": config_dict.get("max_connections"),
            "max_concurrent_requests": config_dict.get("max_concurrent_requests"),
            "stream_read_timeout_seconds": config_dict.get(
                "stream_read_timeout_seconds"
            ),
        }
        for key, config_value in positive_settings.items():
            if config_value is not None and config_value <= 0:
                raise ConfigError(f"`{key}` must be greater than 0.")

        max_keepalive_connections = config_dict.get("max_keepalive_connections")
        if max_keepalive_connections is not None and max_keepalive_connections < 0:
            raise ConfigError("`max_keepalive_connections` must not be negative.")

    @staticmethod
    def validate_retry_and_timeout(config_dict: ConfigDict) -> None:
        """
        Validate the retry, timeout and health-check settings.

        A negative ``num_retries`` would make every request fail with
        "All nodes are unhealthy" without contacting a node, and a
        negative retry interval raises from ``time.sleep`` mid-retry,
        masking the server error that triggered the retry. Zero is
        meaningful for the retry settings (no retries / retry at once)
        and stays allowed; a connection timeout must be positive.

        Args:
            config_dict (ConfigDict): The configuration dictionary to validate.

        Raises:
            ConfigError: If a retry/timeout setting is out of range.
        """
        non_negative_settings: typing.Dict[str, typing.Optional[float]] = {
            "num_retries": config_dict.get("num_retries"),
            "retry_interval_seconds": config_dict.get("retry_interval_seconds"),
            "interval_seconds": config_dict.get("interval_seconds"),
            "healthcheck_interval_seconds": config_dict.get(
                "healthcheck_interval_seconds"
            ),
        }
        for key, config_value in non_negative_settings.items():
            if config_value is not None and not config_value >= 0:
                raise ConfigError(f"`{key}` must not be negative.")

        positive_settings: typing.Dict[str, typing.Optional[float]] = {
            "connection_timeout_seconds": config_dict.get("connection_timeout_seconds"),
            "timeout_seconds": config_dict.get("timeout_seconds"),
        }
        for key, config_value in positive_settings.items():
            if config_value is not None and not config_value > 0:
                raise ConfigError(f"`{key}` must be greater than 0.")

    @staticmethod
    def validate_required_config_fields(config_dict: ConfigDict) -> None:
        """
        Validate the presence of required fields in the configuration dictionary.

        Args:
            config_dict (ConfigDict): The configuration dictionary to validate.

        Raises:
            ConfigError: If the configuration dictionary is missing required fields.
        """
        if not config_dict.get("nodes"):
            raise ConfigError("`nodes` is not defined.")

        if not config_dict.get("api_key"):
            raise ConfigError("`api_key` is not defined.")

    @staticmethod
    def validate_nodes(nodes: typing.List[typing.Union[str, NodeConfigDict]]) -> None:
        """
        Validate the nodes in the configuration dictionary.

        Args:
            nodes (list): The list of nodes to validate.

        Raises:
            ConfigError: If any node is invalid.
        """
        for node in nodes:
            if not ConfigurationValidations.validate_node_fields(node):
                raise ConfigError(
                    " ".join(
                        [
                            "`node` entry must be a URL string or a",
                            "dictionary with the following required keys:",
                            "host, port, protocol",
                        ],
                    ),
                )

    @staticmethod
    def validate_nearest_node(nearest_node: typing.Union[str, NodeConfigDict]) -> None:
        """
        Validate the nearest node in the configuration dictionary.

        Args:
            nearest_node (dict): The nearest node to validate.

        Raises:
            ConfigError: If the nearest node is invalid.
        """
        if not ConfigurationValidations.validate_node_fields(nearest_node):
            raise ConfigError(
                " ".join(
                    [
                        "`nearest_node` entry must be a URL string or a dictionary",
                        "with the following required keys:",
                        "host, port, protocol",
                    ],
                ),
            )

    @staticmethod
    def validate_node_fields(node: typing.Union[str, NodeConfigDict]) -> bool:
        """
        Validate the fields of a node in the configuration dictionary.

        Args:
            node (str | NodeConfigDict): The node to validate.

        Returns:
            bool: True if the node is valid, False otherwise.
        """
        if isinstance(node, str):
            return True
        expected_fields = {"host", "port", "protocol"}
        return expected_fields.issubset(node)

    @staticmethod
    def show_deprecation_warnings(config_dict: ConfigDict) -> None:
        """
        Show deprecation warnings for deprecated configuration fields.

        Args:
            config_dict (ConfigDict): The configuration dictionary
                to check for deprecated fields.
        """
        if config_dict.get("timeout_seconds"):
            logger.warning(
                " ".join(
                    [
                        "Deprecation warning: timeout_seconds is now renamed",
                        "to connection_timeout_seconds",
                    ],
                ),
            )

        if config_dict.get("master_node"):
            logger.warning(
                " ".join(
                    [
                        "Deprecation warning: master_node is now consolidated",
                        "to nodes,starting with Typesense Server v0.12",
                    ],
                ),
            )

        if config_dict.get("read_replica_nodes"):
            logger.warning(
                " ".join(
                    [
                        "Deprecation warning: read_replica_nodes is now",
                        "consolidated to nodes, starting with Typesense Server v0.12",
                    ],
                ),
            )
