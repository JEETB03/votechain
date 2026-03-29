const Voting = artifacts.require("Voting");

const ADMIN_ETH_ADDRESS = "0x26282Ed67921E69dEdD307766FaBB06dA86D9E18";

module.exports = async function (deployer) {
  await deployer.deploy(Voting, "General Election 2026");
  const instance = await Voting.deployed();

  // Register the admin's Ethereum address as a voter on-chain
  await instance.registerVoter(ADMIN_ETH_ADDRESS);
  console.log(`Admin voter registered: ${ADMIN_ETH_ADDRESS}`);
};
