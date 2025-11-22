from flask import Flask, render_template, request, jsonify
import requests
import json

app = Flask(__name__)

@app.route('/')
def index():
    return render_template('index.html')

@app.route('/fetch-content', methods=['POST'])
def fetch_content():
    data = request.get_json()
    url = data.get('url')
    
    if not url:
        return jsonify({'error': 'URL is required'}), 400
        
    try:
        # Add a user agent to mimic a browser
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        
        # 1. Fetch HTML for the client-side (Turndown) conversion
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        response.encoding = response.apparent_encoding
        
        # 2. Call MCP Server for server-side conversion
        server_markdown = ""
        mcp_url = "https://learn.microsoft.com/api/mcp"
        
        # Use standard MCP 'tools/call' method
        mcp_payload = {
            "jsonrpc": "2.0",
            "method": "tools/call",
            "params": {
                "name": "microsoft_docs_fetch",
                "arguments": {
                    "url": url
                }
            },
            "id": 1
        }
        
        try:
            mcp_response = requests.post(mcp_url, json=mcp_payload, timeout=30)
            
            if mcp_response.status_code == 200:
                rpc_result = None
                
                # Try parsing as standard JSON first
                try:
                    rpc_result = mcp_response.json()
                except ValueError:
                    # Check if it's an SSE stream (Server-Sent Events)
                    response_text = mcp_response.text
                    for line in response_text.splitlines():
                        if line.startswith("data: "):
                            try:
                                rpc_result = json.loads(line[6:])
                                break
                            except json.JSONDecodeError:
                                continue
                
                if rpc_result and "result" in rpc_result:
                    result = rpc_result["result"]
                    
                    # Handle MCP protocol response structure
                    # { "content": [ { "type": "text", "text": "..." } ] }
                    if isinstance(result, dict) and "content" in result and isinstance(result["content"], list):
                        text_blocks = [
                            item.get("text", "") 
                            for item in result["content"] 
                            if item.get("type") == "text"
                        ]
                        server_markdown = "\n".join(text_blocks)
                    
                    # Fallback for simpler JSON-RPC responses
                    elif isinstance(result, str):
                        server_markdown = result
                    elif isinstance(result, dict):
                        server_markdown = result.get("content") or result.get("text") or json.dumps(result, indent=2)
                    else:
                        server_markdown = str(result)
                elif rpc_result and "error" in rpc_result:
                    server_markdown = f"MCP Error: {json.dumps(rpc_result.get('error', 'Unknown error'))}"
                else:
                    # If we couldn't parse JSON or find a result, return raw text (or a subset if it's too long)
                    server_markdown = mcp_response.text if not rpc_result else "No result found in response"
            else:
                server_markdown = f"MCP Server Error ({mcp_response.status_code}): {mcp_response.text}"
                
        except Exception as e:
            server_markdown = f"Failed to call MCP server: {str(e)}"
        
        return jsonify({
            'html': response.text,
            'server_markdown': server_markdown
        })
    except requests.RequestException as e:
        return jsonify({'error': str(e)}), 500

if __name__ == "__main__":
    app.run(debug=True, port=5000)
