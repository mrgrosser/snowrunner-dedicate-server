import test from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { enterAssignedCampaign, localEntryPermit } from "./assigned_entry.mjs";

function fixture() {
    const context = {
        permit:{player:"tester",world:"testing",level:"level_us_01_01",slot:2},
        verifySave(){}, gamePid:()=>7,
        receipt() { return {authenticated:true, entry_session:"a".repeat(32), game_pid:7, player:"tester",
            captured_at_ms:Date.now()-1, world:"testing", assigned_level:"level_us_01_01", level:this.level}; },
        level:"level_main_menu_us"
    };
    const actions=[];
    const game = {current:{window:{id:1}}, connect:async()=>({state:"title",focused:true,id:"fresh"}),
        waitFor:async()=>({state:"driving",focused:true}),
        async step(action,id,guard) {
            if (this.before) this.before(action);
            guard(this.current.window);
            actions.push(action);
            const state = {start:"main",loadGame:"slots",loadCampaign:"loading"}[action];
            if (state === "loading") context.level="level_us_01_01";
            return {state,focused:true,id:"fresh"};
        }};
    return {game,context,actions};
}
test("the assigned map must be witnessed after all three ordinary UI transitions", async()=>{
    const {game,context,actions}=fixture();
    const result=await enterAssignedCampaign(game,context);
    assert.deepEqual(actions,["start","loadGame","loadCampaign"]);
    assert.equal(result.level,context.permit.level);
});
test("assignment or file changed during the picker preflight cancels before the selection",async()=>{
    for (const kind of ["world","grant","file","pid","assigned","stale"]) {
        const {game,context,actions}=fixture();
        const read=context.receipt.bind(context);
        game.before=action=>{
            if(action!=="loadCampaign") return;
            if(kind==="file") context.verifySave=()=>{ throw Error("different campaign"); };
            if(kind==="pid") context.gamePid=()=>9;
            if(kind==="world") context.receipt=()=>({...read(),world:"another"});
            if(kind==="grant") context.receipt=()=>({...read(),entry_session:"c".repeat(32)});
            if(kind==="assigned") context.receipt=()=>({...read(),assigned_level:"level_us_02_01"});
            if(kind==="stale") context.receipt=()=>({...read(),captured_at_ms:Date.now()-10000});
        };
        await assert.rejects(enterAssignedCampaign(game,context));
        assert.deepEqual(actions,["start","loadGame"]);
    }
});
test("an already active campaign is never interrupted",async()=>{
    const {game,context,actions}=fixture();
    game.connect=async()=>({state:"driving",focused:true,id:"fresh"});
    await assert.rejects(enterAssignedCampaign(game,context),/title or main/);
    assert.deepEqual(actions,[]);
});

test("a map sensor on a loading screen cannot prove playable arrival",async()=>{
    const {game,context}=fixture();
    game.waitFor=async()=>({state:"loading",focused:true});
    await assert.rejects(enterAssignedCampaign(game,context),/playable screen/);
});

test("the permit binds the certificate, disposable slot record and exact campaign content", t=>{
    const profile=mkdtempSync(join(tmpdir(),"assigned-entry-"));
    t.after(()=>rmSync(profile,{recursive:true,force:true}));
    const remote=join(profile,"1465360","remote");
    mkdirSync(remote,{recursive:true});
    const digest = value => createHash("sha256").update(value).digest("hex");
    const registration=JSON.stringify({slot:2,remote});
    const file=join(remote,"CompleteSave1.cfg");
    const save=level=>JSON.stringify({CompleteSave1:{SslValue:{lastLoadedLevel:level}}})+"\0";
    const campaign=save("level_us_01_01");
    const permit={world:"lab",player:"driver",slot:2,level:"level_us_01_01",
        serverCertificateSha256:digest("local test pin"),sourceRegistrationSha256:digest(registration),
        campaignSha256:digest(campaign)};
    const permitFile=join(profile,"entry.json");
    const pinnedCert=join(profile,"host.pem"), registered=join(profile,"disposable.json");
    writeFileSync(permitFile,JSON.stringify(permit));
    writeFileSync(pinnedCert,"local test pin");
    writeFileSync(registered,registration);
    writeFileSync(file,campaign);
    const guard=localEntryPermit(profile,permitFile);
    guard.verifySave();
    writeFileSync(pinnedCert,"other");
    assert.throws(()=>guard.verifySave(),/certificate/);
    writeFileSync(pinnedCert,"local test pin");
    writeFileSync(registered,JSON.stringify({slot:1,remote}));
    assert.throws(()=>guard.verifySave(),/registration/);
    writeFileSync(registered,registration);
    const other=save("level_us_02_01");
    writeFileSync(file,other);
    assert.throws(()=>guard.verifySave(),/Campaign changed/);
    writeFileSync(permitFile,JSON.stringify({...permit,campaignSha256:digest(other)}));
    assert.throws(()=>localEntryPermit(profile,permitFile).verifySave(),/another map/);
});
