async function refresh() {
  try {
    const response = await fetch('/api/info', {cache: 'no-store'});
    if (!response.ok) throw new Error('API unavailable');
    const data = await response.json();
    for (const key of ['name', 'version', 'hostname', 'namespace', 'deployment', 'pod_ip']) document.getElementById(key).textContent = data[key];
    document.getElementById('status').textContent = 'API operational';
  } catch (_) {
    document.getElementById('status').textContent = 'API unavailable';
  }
}
refresh();
setInterval(refresh, 10000);