import {createHash, randomBytes} from 'node:crypto';
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';

const target = [91829, 31968, 14339];
function distance(a,b) {
    if (!Array.isArray(a) || a.length!==b.length || !a.every(Number.isFinite)) return Infinity;
    return Math.hypot(...a.map((v,i) => v-b[i]));
}
const hash = bytes => createHash('sha256').update(bytes).digest('hex');
function check(ok, message) { if (!ok) throw Error(message); }

export function checkScene(survey, receipt, pid, now=Date.now()) {
    const fresh = time => Number.isSafeInteger(time) && time <= now && now-time <= 5000;
    check(pid > 0 && survey.pid === pid && receipt.game_pid === pid &&
        fresh(survey.timestamp_ms) && fresh(receipt.captured_at_ms) &&
        receipt.level === 'level_ru_test_polygon', 'Wrong or stale game scene');
    check(survey.trucks.length === 2 && new Set(survey.trucks.map(t=>t.identity)).size === 2,
        'Expected the two original vehicles');
    const player = survey.trucks.find(t=>t.player && t.registered);
    const idle = survey.trucks.find(t=>!t.player && !t.registered);
    check(player && idle && distance(player.xyz,[86.077,31.780,14.109]) < 0.05 &&
        distance(idle.xyz,[113.294,32.573,-10.258]) < 0.05 &&
        distance(player.basis,[.9991,.0020,.0415,-.0032,.9996,.0284,-.0414,-.0286,.9987]) < .012,
        'Stock vehicles or camera origin changed');
}

// Reference is the manually confirmed stock pre-Add frame from the same retail build.
export function checkPreview(referenceBytes, image, decode) {
    check(hash(referenceBytes) === 'dd76ecd4c56460cb4842f96140d491fb19f6f769c145f1935e6e809cfbecbbd4',
        'Unrecognized stock preview reference');
    const reference = decode(referenceBytes), actual = decode(image);
    check([reference,actual].every(p=>p.width === 1282 && p.height === 752), 'Game geometry changed');
    const regions = [[775,55,995,80,9],[775,307,1210,328,8],[773,439,1205,504,9],
        [776,572,866,600,9],[580,274,697,357,20]];
    for (const [x0,y0,x1,y1,limit] of regions) {
        let sum=0, samples=0;
        for(let y=y0;y<y1;y+=2) for(let x=x0;x<x1;x+=2) {
            const offset=4*(y*actual.width+x);
            for(let c=0;c<3;c++) sum+=Math.abs(reference.data[offset+c]-actual.data[offset+c]);
            samples+=3;
        }
        check(sum/samples <= limit, 'Stock catalog, placement ghost, or Add control changed');
    }
}

export function prepare(directory, gamePid) {
    check(Number.isSafeInteger(gamePid) && gamePid > 0,'Game process is required');
    const challenge = {challenge:randomBytes(16).toString('hex'),game_pid:gamePid};
    writeFileSync(join(directory,'challenge.json'),JSON.stringify(challenge),{flag:'w'});
    return challenge;
}

export function validate(bytes, trustedDigest, challenge, now=Date.now()) {
    check(/^[a-f0-9]{64}$/.test(trustedDigest) && hash(bytes)===trustedDigest,'Untrusted server response');
    const g=JSON.parse(bytes);
    check(/^[a-f0-9]{32}$/.test(challenge.challenge) && g.challenge===challenge.challenge &&
        Number.isSafeInteger(challenge.game_pid) && challenge.game_pid>0 && g.game_pid===challenge.game_pid &&
        g.version===1 && g.operation==='spawn_ck1500' && g.world==='pg_spawn_trial' &&
        g.build===26218478 && JSON.stringify(g.target_mm)===JSON.stringify(target) &&
        Number.isSafeInteger(g.revision) && g.revision>0 &&
        Number.isSafeInteger(g.issued_ms) && Number.isSafeInteger(g.expires_ms) &&
        g.expires_ms-g.issued_ms===120000 && g.issued_ms<=now && now<g.expires_ms,'Invalid or expired placement grant');
    return g;
}

export async function consume({directory,trustedDigest,game,window,gamePid,survey,receipt,decode}) {
    const challenge = JSON.parse(readFileSync(join(directory,'challenge.json')));
    const bytes = readFileSync(join(directory,'grant.json'));
    const grant = validate(bytes,trustedDigest,challenge);
    const readings = await survey();
    const capture = await game.sky.get_window_state({window,include_screenshot:true,include_text:false});
    check(capture.window.id===window.id && capture.screenshots.length===1,'Unexpected game window or modal');
    const frame = capture.screenshots[0];
    checkPreview(readFileSync(join(directory,'preview.jpg')),Buffer.from(frame.url.split(',')[1],'base64'),decode);
    checkScene(readings,receipt(),gamePid(window));
    check(readings.pid===grant.game_pid && game.foreground(window),'Game process or focus changed');
    validate(bytes,trustedDigest,JSON.parse(readFileSync(join(directory,'challenge.json'))));
    // A failure after claiming the grant is ambiguous and must never repeat a click.
    writeFileSync(join(directory,'grant-'+grant.challenge+'.used'),String(grant.revision),{flag:'wx'});
    await game.sky.click({window,screenshotId:frame.id,x:821,y:587});
    return grant.revision;
}
