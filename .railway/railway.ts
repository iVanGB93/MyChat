import { defineRailway, github, project, service, volume } from "railway/iac";
// This repository manages only its own resources in the environment. Other
// repositories export their own partial name.
// See https://docs.railway.com/infrastructure-as-code#multi-repo-projects
export const partial = "MyChat";
export default defineRailway(() => {
  const directoryData = volume("axonic-directory-data", { region: "us-east4-eqdc4a", sizeMB: 512 });
  const MyChat = service("MyChat", {
    source: github("iVanGB93/MyChat", { branch: "main", checkSuites: false }),
    build: { buildEnvironment: "V3", builder: "RAILPACK" },
    start: "python manage.py migrate --noinput && python manage.py collectstatic --noinput && daphne -b 0.0.0.0 -p $PORT config.asgi:application",
    healthcheck: "/ready/",
    replicas: { "us-east4-eqdc4a": 1 },
    domains: ["axonic.qbared.com", "chat.qbared.com"],
    networking: { privateNetworkEndpoint: "mychat" },
    volumeMounts: { "/var/lib/axonic-directory": directoryData },
  });

  return project("MyChat", {
    variables: { managed: false },
    resources: [MyChat, directoryData],
  });
});
