// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract Voting {
    struct Candidate {
        uint id;
        string name;
        string party;
        uint voteCount;
    }

    struct Voter {
        bool isRegistered;
        bool hasVoted;
        uint votedCandidateId;
    }

    address public admin;
    string public electionName;
    uint public votingStart;
    uint public votingEnd;

    mapping(uint => Candidate) public candidates;
    mapping(address => Voter) public voters;
    uint public candidatesCount;

    event CandidateAdded(uint id, string name, string party);
    event VoterRegistered(address voter);
    event VoteCast(address voter, uint candidateId);
    event ElectionPeriodSet(uint start, uint end);

    modifier onlyAdmin() {
        require(msg.sender == admin, "Only admin");
        _;
    }

    modifier votingOpen() {
        require(block.timestamp >= votingStart && block.timestamp <= votingEnd, "Voting not open");
        _;
    }

    constructor(string memory _electionName) {
        admin = msg.sender;
        electionName = _electionName;
    }

    function setVotingPeriod(uint _start, uint _end) public onlyAdmin {
        require(_end > _start, "Invalid period");
        votingStart = _start;
        votingEnd = _end;
        emit ElectionPeriodSet(_start, _end);
    }

    function addCandidate(string memory _name, string memory _party) public onlyAdmin {
        candidatesCount++;
        candidates[candidatesCount] = Candidate(candidatesCount, _name, _party, 0);
        emit CandidateAdded(candidatesCount, _name, _party);
    }

    function registerVoter(address _voter) public onlyAdmin {
        require(!voters[_voter].isRegistered, "Already registered");
        voters[_voter].isRegistered = true;
        emit VoterRegistered(_voter);
    }

    function vote(uint _candidateId) public votingOpen {
        Voter storage sender = voters[msg.sender];
        require(sender.isRegistered, "Not registered");
        require(!sender.hasVoted, "Already voted");
        require(_candidateId > 0 && _candidateId <= candidatesCount, "Invalid candidate");

        sender.hasVoted = true;
        sender.votedCandidateId = _candidateId;
        candidates[_candidateId].voteCount++;

        emit VoteCast(msg.sender, _candidateId);
    }

    function getCandidate(uint _id) public view returns (uint, string memory, string memory, uint) {
        Candidate memory c = candidates[_id];
        return (c.id, c.name, c.party, c.voteCount);
    }

    function getVoterStatus(address _voter) public view returns (bool, bool, uint) {
        Voter memory v = voters[_voter];
        return (v.isRegistered, v.hasVoted, v.votedCandidateId);
    }

    function isVotingOpen() public view returns (bool) {
        return block.timestamp >= votingStart && block.timestamp <= votingEnd;
    }
}
