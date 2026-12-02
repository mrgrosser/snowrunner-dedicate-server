import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {checkScene,validate} from './proving_add.mjs';

const challenge={challenge:'ab'.repeat(16),game_pid:4321};
const grant={...challenge,version:1,operation:'spawn_ck1500',world:'pg_spawn_trial',
    build:26218478,target_mm:[91829,31968,14339],issued_ms:100,expires_ms:120100,revision:1};
const encode=object=>Buffer.from(JSON.stringify(object));
const sha=bytes=>createHash('sha256').update(bytes).digest('hex');
test('accepts exact Docker intent only within its lifetime',()=>{
    const bytes=encode(grant);
    assert.equal(validate(bytes,sha(bytes),challenge,101).revision,1);
    for(const when of [99,120100]) assert.throws(()=>validate(bytes,sha(bytes),challenge,when));
    for(const changed of [{target_mm:[91829,31968,14340]},{operation:'remove'},
        {world:'other'},{build:1},{game_pid:4322},{revision:0},{expires_ms:120101}]) {
        const invalid=encode({...grant,...changed});
        assert.throws(()=>validate(invalid,sha(invalid),challenge,101));
    }
    assert.throws(()=>validate(bytes,'0'.repeat(64),challenge,101));
});
test('requires a fresh exact-map witness of both unchanged original trucks',()=>{
    const survey={pid:4321,timestamp_ms:1999,trucks:[
        {identity:'one',player:true,registered:true,xyz:[86.077,31.780,14.109],
            basis:[.9991,.0020,.0415,-.0032,.9996,.0284,-.0414,-.0286,.9987]},
        {identity:'two',player:false,registered:false,xyz:[113.294,32.573,-10.258]}]};
    const receipt={game_pid:4321,level:'level_ru_test_polygon',captured_at_ms:1999};
    checkScene(survey,receipt,4321,2000);
    assert.throws(()=>checkScene(survey,receipt,4321,9000));
    assert.throws(()=>checkScene(survey,{...receipt,level:'level_us_01_01'},4321,2000));
    assert.throws(()=>checkScene(survey,receipt,1234,2000));
    survey.trucks.push({...survey.trucks[1],identity:'additional'});
    assert.throws(()=>checkScene(survey,receipt,4321,2000));
});
