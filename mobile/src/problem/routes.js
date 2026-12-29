export function drawingRoutes(childId, entry) {
  const fromPlay = entry === 'play';
  const query = '?entry=' + (fromPlay ? 'play' : 'profile');
  const root = `/problem/${childId}`;
  return {
    workspace: root + query,
    map: root + '/progress' + query,
    replay: (level) => root + query + '&replay=' + encodeURIComponent(level),
    home: fromPlay ? `/play/${childId}` : `/child/${childId}`,
    homeLabel: fromPlay ? 'Back to play' : 'Back to child profile',
  };
}
