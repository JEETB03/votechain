from web3 import Web3
w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:7545"))
print("connected:", w3.is_connected())
print("chain_id:", w3.eth.chain_id)
for i, a in enumerate(w3.eth.accounts):
    bal = w3.eth.get_balance(a)
    print(f"  [{i}] {a}  {w3.from_wei(bal, 'ether'):.4f} ETH")
