const Voting = artifacts.require("Voting");

module.exports = async function(callback) {
  try {
    const userAddress = "0x2eE57c42415576Ea38cAE8B3f0Ee1af774703021";
    const instance = await Voting.deployed();
    
    console.log(`Checking registration for ${userAddress}...`);
    const status = await instance.getVoterStatus(userAddress);
    
    if (status[0]) {
      console.log("Voter already registered.");
    } else {
      console.log(`Registering voter: ${userAddress}...`);
      await instance.registerVoter(userAddress);
      console.log("Registration successful!");
    }
    
    // Also add a candidate if count is 0
    const count = await instance.candidatesCount();
    if (count == 0) {
      console.log("No candidates found. Adding 'Alice'...");
      await instance.addCandidate("Alice", "Blue Party");
      console.log("Candidate added.");
    }

    callback();
  } catch (error) {
    console.error("Error in script:", error);
    callback(error);
  }
};
