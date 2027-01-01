# PeerdomClient

PeerdomClient is a Python client for interacting with the Peerdom API, which allows organizations to manage their data within Peerdom. This client provides a convenient way to access and perform CRUD operations on peers, roles, and circles through a simple interface.

## Installation

You can install the PeerdomClient using pip:

```bash
pip install peerdomclient
```

## Usage

To use the PeerdomClient, you need to obtain an API key from Peerdom. Once you have the API key, you can instantiate the client and start making API calls.

Here's an example of how to use the PeerdomClient:

```python
from peerdomclient import PeerdomClient

# Initialize the client
api_key = "your-api-key"
client = PeerdomClient(api_key)

# Get a list of peers
peers = client.get_peers(limit=10)
for peer in peers:
    print(peer)

# Get details of a specific peer
peer_id = "3c2a1b0d-9e8f-4a7b-8c6d-5e4f3a2b1c0d"  # replace with the id of a peer
peer = client.get_peer(peer_id)
print(peer)

# Create a new peer
new_peer = client.create_peer(first_name="John", last_name="Doe")
print(new_peer)

# Update an existing peer
peer_id = new_peer["id"]
updated_peer = client.update_peer(
    peer_id=peer_id, first_name="Jane", last_name="Doe", birthdate="1990-01-01"
)
print(updated_peer)

# Let a peer go
client.delete_peer(peer_id)
print("Peer has left.")
```

Replace `"your-api-key"` with your actual API key and `peer_id` with the id of the peer you want to retrieve.

### Options

| Option | Default | Meaning |
| --- | --- | --- |
| `max_retries` | `3` | How often a request is sent when the API answers that there were too many. |
| `api_url` | `https://api.peerdom.org/v1` | Address of the API. It must start with `https://`, because your API key is sent with every request. |
| `timeout` | `(5, 30)` | Seconds to wait for the API, as one number or as `(connect, read)`. |
| `allow_http` | `False` | Accept an `http://` address too. Only for local testing: your API key and all data are then sent unencrypted. |

### Errors and logging

When the API refuses a request, the client raises `requests.HTTPError`; the API's answer is in `error.response`. A timeout or a failed connection raises the exception of `requests` for it. The client does not follow redirects, so that your API key only goes to `api_url`.

The client logs to the logger `PeerdomClient`, at the level your application sets: the method and address of each request, and the status of a failed one. The address contains the ids you pass. The content of requests and answers is never logged.

### Upgrading to 0.3.0

- Python 3.10 or newer is needed.
- `api_url` must start with `https://`, unless you set `allow_http=True`.
- A request that is still refused with a 429 after the last attempt raises `requests.HTTPError`. It returned `None` before.
- `update_circle` works: the API refused every call before. It takes all values but the id by name, and no longer has `map_id` and `electable`, which the API refuses.
- `update_role` takes all values but the id and the name by name, and no longer has `map_id`, which the API refuses.
- `create_role` needs a `parent_id`, as the API does.
- `get_root_node` uses the map you pass, and no longer returns an external circle. Like `get_active_map`, it raises `LookupError` when it finds nothing.

## Documentation

For more details on the available methods and parameters, please refer to the [API documentation](https://api.peerdom.org/v1/docs).

## Contributing

Contributions to the PeerdomClient are welcome! If you find a bug, have a suggestion, or want to contribute code improvements, please open an issue or submit a pull request on the [GitHub repository](https://github.com/peerdom/peerdom-client-python).

## License

This project is licensed under the [MIT License](https://opensource.org/licenses/MIT).
