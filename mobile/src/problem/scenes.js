import { Image, StyleSheet } from 'react-native';

const WORKSHEETS = Object.freeze({
  'PS-101': require('../../assets/worksheets/PS-101.png'),
  'PS-104': require('../../assets/worksheets/PS-104.png'),
  'PS-108': require('../../assets/worksheets/PS-108.png'),
  'PS-111': require('../../assets/worksheets/PS-111.png'),
  'PS-112': require('../../assets/worksheets/PS-112.png'),
});

export default function Scene({ name, onLoad, onError }) {
  if (!Object.hasOwn(WORKSHEETS, name)) return null;
  return <Image source={WORKSHEETS[name]} style={styles.worksheet} resizeMode="contain"
    accessible={false} onLoad={onLoad} onError={onError} />;
}

const styles = StyleSheet.create({
  worksheet: { ...StyleSheet.absoluteFill, width: '100%', height: '100%' },
});
