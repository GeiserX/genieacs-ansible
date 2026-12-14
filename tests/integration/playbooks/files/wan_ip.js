const igd = declare("InternetGatewayDevice.WANDevice.*.WANConnectionDevice.*.WANIPConnection.*.ExternalIPAddress", {value: Date.now()});
let ip = "";
for (const p of igd) if (p.value && p.value[0]) ip = p.value[0];
return {writable: false, value: [ip, "xsd:string"]};
