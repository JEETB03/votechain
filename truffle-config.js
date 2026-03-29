module.exports = {
  networks: {
    development: {
      host: "127.0.0.1",
      port: 7545,
      network_id: "*",
      from: "0x26282Ed67921E69dEdD307766FaBB06dA86D9E18",
    },
  },
  compilers: {
    solc: {
      version: "0.8.0",
    },
  },
};
